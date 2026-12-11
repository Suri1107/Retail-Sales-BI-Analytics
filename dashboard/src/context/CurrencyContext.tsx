import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  ReactNode,
} from 'react';
import { FXRatesResponse, UserPreferences } from '../types';
import { apiService } from '../services/api';
import { useAuth } from './AuthContext';
import {
  CANONICAL_BASE_CURRENCY,
  CountryCurrencyConfig,
  DEFAULT_COUNTRY,
  DEFAULT_REGION,
  FALLBACK_GBP_RATES,
  GLOBAL_REGIONS,
  GlobalRegion,
  convertFromGBP,
  getCountriesForRegion,
  getCountryConfig,
  isValidRegion,
} from '../utils/geographyCurrency';

const STORAGE_REGION_KEY = 'retail_bi_region';
const STORAGE_COUNTRY_KEY = 'retail_bi_country';
const STORAGE_FX_KEY = 'retail_bi_fx_rates_cache';

export interface FormatCurrencyOptions {
  minimumFractionDigits?: number;
  maximumFractionDigits?: number;
}

interface CurrencyContextType {
  regions: GlobalRegion[];
  region: GlobalRegion;
  country: string;
  countryConfig: CountryCurrencyConfig;
  availableCountries: CountryCurrencyConfig[];
  currencyCode: string;
  currencySymbol: string;
  currencyName: string;
  locale: string;
  baseCurrency: string;
  exchangeRate: number;
  rates: Record<string, number>;
  rateTimestamp: string;
  rateSource: string;
  isLiveRate: boolean;
  isRefreshingRates: boolean;
  setRegion: (newRegion: GlobalRegion) => void;
  setCountry: (newCountry: string) => void;
  refreshRates: () => Promise<void>;
  convertAmount: (amountGBP: number) => number;
  formatCurrency: (amountGBP: number, options?: FormatCurrencyOptions) => string;
  formatConvertedValue: (convertedAmount: number, options?: FormatCurrencyOptions) => string;
  formatCompactCurrency: (amountGBP: number) => string;
}

const CurrencyContext = createContext<CurrencyContextType | undefined>(undefined);

function loadInitialSelection(): { region: GlobalRegion; country: string } {
  const savedCountryRaw = localStorage.getItem(STORAGE_COUNTRY_KEY);
  const savedRegionRaw = localStorage.getItem(STORAGE_REGION_KEY);

  if (savedCountryRaw) {
    const cfg = getCountryConfig(savedCountryRaw);
    if (cfg.country.toLowerCase() === savedCountryRaw.trim().toLowerCase()) {
      return { region: cfg.region, country: cfg.country };
    }
  }
  if (savedRegionRaw && isValidRegion(savedRegionRaw)) {
    const first = getCountriesForRegion(savedRegionRaw)[0];
    if (first) {
      return { region: savedRegionRaw, country: first.country };
    }
  }
  return { region: DEFAULT_REGION, country: DEFAULT_COUNTRY };
}

function loadCachedFx(): FXRatesResponse {
  try {
    const raw = localStorage.getItem(STORAGE_FX_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as FXRatesResponse;
      if (parsed && parsed.rates && parsed.fetched_at) {
        return parsed;
      }
    }
  } catch {
    // ignore corrupt cache
  }
  const nowIso = new Date().toISOString();
  return {
    base_currency: CANONICAL_BASE_CURRENCY,
    rates: FALLBACK_GBP_RATES,
    is_live: false,
    source: 'cached_reference_fallback',
    fetched_at: nowIso,
    provider_updated_at: nowIso,
    cache_ttl_seconds: 900,
  };
}

export const CurrencyProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const { isAuthenticated, tenantId } = useAuth();
  const initial = useMemo(() => loadInitialSelection(), []);

  const [region, setRegionState] = useState<GlobalRegion>(initial.region);
  const [country, setCountryState] = useState<string>(initial.country);
  const [fxPayload, setFxPayload] = useState<FXRatesResponse>(() => loadCachedFx());
  const [isRefreshingRates, setIsRefreshingRates] = useState<boolean>(false);

  const prefsSnapshotRef = useRef<UserPreferences | null>(null);
  const skipNextPersistRef = useRef<boolean>(false);

  const countryConfig = useMemo(() => getCountryConfig(country), [country]);
  const availableCountries = useMemo(() => getCountriesForRegion(region), [region]);

  const currencyCode = countryConfig.currencyCode;
  const currencySymbol = countryConfig.currencySymbol;
  const currencyName = countryConfig.currencyName;
  const locale = countryConfig.locale;
  const exchangeRate = useMemo(() => {
    if (currencyCode === CANONICAL_BASE_CURRENCY) return 1.0;
    return fxPayload.rates[currencyCode] ?? FALLBACK_GBP_RATES[currencyCode] ?? 1.0;
  }, [currencyCode, fxPayload.rates]);

  const fetchFxRates = useCallback(async (forceRefresh: boolean = false) => {
    setIsRefreshingRates(true);
    try {
      const data = await apiService.getFxRates(forceRefresh);
      setFxPayload(data);
      localStorage.setItem(STORAGE_FX_KEY, JSON.stringify(data));
    } catch {
      // Retain cached / reference fallback silently
    } finally {
      setIsRefreshingRates(false);
    }
  }, []);

  // Load live/cached rates on startup and refresh every 15 minutes
  useEffect(() => {
    fetchFxRates(false);
    const interval = window.setInterval(() => {
      fetchFxRates(false);
    }, 15 * 60 * 1000);
    return () => window.clearInterval(interval);
  }, [fetchFxRates]);

  // Restore saved region & country preference when authenticated
  useEffect(() => {
    if (!isAuthenticated) {
      prefsSnapshotRef.current = null;
      return;
    }
    let mounted = true;
    apiService
      .getUserPreferences()
      .then((prefs) => {
        if (!mounted || !prefs) return;
        prefsSnapshotRef.current = prefs;
        const ui = prefs.ui_settings_json || {};
        const savedCountry = typeof ui.country === 'string' ? ui.country : null;
        if (savedCountry) {
          const cfg = getCountryConfig(savedCountry);
          if (cfg.country.toLowerCase() === savedCountry.trim().toLowerCase()) {
            skipNextPersistRef.current = true;
            setRegionState(cfg.region);
            setCountryState(cfg.country);
            localStorage.setItem(STORAGE_REGION_KEY, cfg.region);
            localStorage.setItem(STORAGE_COUNTRY_KEY, cfg.country);
          }
        }
      })
      .catch(() => {});

    return () => {
      mounted = false;
    };
  }, [isAuthenticated, tenantId]);

  const persistSelection = useCallback(
    (nextRegion: GlobalRegion, nextCountry: string) => {
      localStorage.setItem(STORAGE_REGION_KEY, nextRegion);
      localStorage.setItem(STORAGE_COUNTRY_KEY, nextCountry);

      if (!isAuthenticated) return;
      if (skipNextPersistRef.current) {
        skipNextPersistRef.current = false;
        return;
      }

      const basePrefs = prefsSnapshotRef.current;
      const payload: UserPreferences = {
        default_tab: basePrefs?.default_tab || 'overview',
        default_date_range: basePrefs?.default_date_range || '30d',
        default_sort_by: basePrefs?.default_sort_by || 'net_revenue',
        filters_json: basePrefs?.filters_json || {},
        ui_settings_json: {
          ...(basePrefs?.ui_settings_json || {}),
          region: nextRegion,
          country: nextCountry,
          currency: getCountryConfig(nextCountry).currencyCode,
        },
      };
      prefsSnapshotRef.current = payload;
      apiService.saveUserPreferences(payload).catch(() => {});
    },
    [isAuthenticated]
  );

  const setRegion = useCallback(
    (newRegion: GlobalRegion) => {
      const regionCountries = getCountriesForRegion(newRegion);
      const currentInRegion = regionCountries.find((c) => c.country === country);
      const nextCountry = currentInRegion ? currentInRegion.country : regionCountries[0]?.country || DEFAULT_COUNTRY;
      setRegionState(newRegion);
      setCountryState(nextCountry);
      persistSelection(newRegion, nextCountry);
    },
    [country, persistSelection]
  );

  const setCountry = useCallback(
    (newCountry: string) => {
      const cfg = getCountryConfig(newCountry);
      setRegionState(cfg.region);
      setCountryState(cfg.country);
      persistSelection(cfg.region, cfg.country);
    },
    [persistSelection]
  );

  const convertAmount = useCallback(
    (amountGBP: number): number => convertFromGBP(amountGBP, currencyCode, fxPayload.rates),
    [currencyCode, fxPayload.rates]
  );

  const formatConvertedValue = useCallback(
    (convertedAmount: number, options?: FormatCurrencyOptions): string => {
      const safe = Number.isFinite(convertedAmount) ? convertedAmount : 0;
      const defaultDigits = countryConfig.zeroDecimal ? 0 : 2;
      const minDigits = options?.minimumFractionDigits ?? defaultDigits;
      const maxDigits = options?.maximumFractionDigits ?? Math.max(minDigits, defaultDigits);

      try {
        return new Intl.NumberFormat(locale, {
          style: 'currency',
          currency: currencyCode,
          minimumFractionDigits: minDigits,
          maximumFractionDigits: maxDigits,
        }).format(safe);
      } catch {
        const sign = safe < 0 ? '-' : '';
        const absFormatted = Math.abs(safe).toLocaleString('en-US', {
          minimumFractionDigits: minDigits,
          maximumFractionDigits: maxDigits,
        });
        return `${sign}${currencySymbol}${absFormatted}`;
      }
    },
    [countryConfig.zeroDecimal, currencyCode, currencySymbol, locale]
  );

  const formatCurrency = useCallback(
    (amountGBP: number, options?: FormatCurrencyOptions): string => {
      return formatConvertedValue(convertAmount(amountGBP), options);
    },
    [convertAmount, formatConvertedValue]
  );

  const formatCompactCurrency = useCallback(
    (amountGBP: number): string => {
      const converted = convertAmount(amountGBP);
      const sign = converted < 0 ? '-' : '';
      const abs = Math.abs(converted);
      const sym = currencySymbol;

      if (abs >= 1_000_000_000) {
        return `${sign}${sym}${(abs / 1_000_000_000).toFixed(2)}B`;
      }
      if (abs >= 1_000_000) {
        return `${sign}${sym}${(abs / 1_000_000).toFixed(1)}M`;
      }
      if (abs >= 1_000) {
        return `${sign}${sym}${(abs / 1_000).toFixed(0)}k`;
      }
      return `${sign}${sym}${Math.round(abs).toLocaleString(locale)}`;
    },
    [convertAmount, currencySymbol, locale]
  );

  const value: CurrencyContextType = {
    regions: GLOBAL_REGIONS,
    region,
    country,
    countryConfig,
    availableCountries,
    currencyCode,
    currencySymbol,
    currencyName,
    locale,
    baseCurrency: fxPayload.base_currency || CANONICAL_BASE_CURRENCY,
    exchangeRate,
    rates: fxPayload.rates,
    rateTimestamp: fxPayload.fetched_at,
    rateSource: fxPayload.source,
    isLiveRate: fxPayload.is_live,
    isRefreshingRates,
    setRegion,
    setCountry,
    refreshRates: () => fetchFxRates(true),
    convertAmount,
    formatCurrency,
    formatConvertedValue,
    formatCompactCurrency,
  };

  return <CurrencyContext.Provider value={value}>{children}</CurrencyContext.Provider>;
};

export const useCurrency = (): CurrencyContextType => {
  const ctx = useContext(CurrencyContext);
  if (!ctx) {
    throw new Error('useCurrency must be used within a CurrencyProvider');
  }
  return ctx;
};
