export type GlobalRegion =
  | 'Asia-Pacific'
  | 'Europe'
  | 'North America'
  | 'South America'
  | 'Middle East & Africa';

export const GLOBAL_REGIONS: GlobalRegion[] = [
  'Asia-Pacific',
  'Europe',
  'North America',
  'South America',
  'Middle East & Africa',
];

export interface CountryCurrencyConfig {
  country: string;
  iso2: string;
  region: GlobalRegion;
  currencyCode: string;
  currencySymbol: string;
  currencyName: string;
  locale: string;
  zeroDecimal?: boolean;
}

export const DEFAULT_REGION: GlobalRegion = 'Asia-Pacific';
export const DEFAULT_COUNTRY = 'India';
export const CANONICAL_BASE_CURRENCY = 'GBP';

export const COUNTRY_CURRENCY_CATALOG: CountryCurrencyConfig[] = [
  // Asia-Pacific (India first as default)
  { country: 'India', iso2: 'IN', region: 'Asia-Pacific', currencyCode: 'INR', currencySymbol: '₹', currencyName: 'Indian Rupee', locale: 'en-IN' },
  { country: 'Japan', iso2: 'JP', region: 'Asia-Pacific', currencyCode: 'JPY', currencySymbol: '¥', currencyName: 'Japanese Yen', locale: 'ja-JP', zeroDecimal: true },
  { country: 'Australia', iso2: 'AU', region: 'Asia-Pacific', currencyCode: 'AUD', currencySymbol: 'A$', currencyName: 'Australian Dollar', locale: 'en-AU' },
  { country: 'Singapore', iso2: 'SG', region: 'Asia-Pacific', currencyCode: 'SGD', currencySymbol: 'S$', currencyName: 'Singapore Dollar', locale: 'en-SG' },
  { country: 'China', iso2: 'CN', region: 'Asia-Pacific', currencyCode: 'CNY', currencySymbol: '¥', currencyName: 'Chinese Yuan', locale: 'zh-CN' },
  { country: 'South Korea', iso2: 'KR', region: 'Asia-Pacific', currencyCode: 'KRW', currencySymbol: '₩', currencyName: 'South Korean Won', locale: 'ko-KR', zeroDecimal: true },
  { country: 'Indonesia', iso2: 'ID', region: 'Asia-Pacific', currencyCode: 'IDR', currencySymbol: 'Rp', currencyName: 'Indonesian Rupiah', locale: 'id-ID', zeroDecimal: true },
  { country: 'Thailand', iso2: 'TH', region: 'Asia-Pacific', currencyCode: 'THB', currencySymbol: '฿', currencyName: 'Thai Baht', locale: 'th-TH' },
  { country: 'Malaysia', iso2: 'MY', region: 'Asia-Pacific', currencyCode: 'MYR', currencySymbol: 'RM', currencyName: 'Malaysian Ringgit', locale: 'ms-MY' },
  { country: 'New Zealand', iso2: 'NZ', region: 'Asia-Pacific', currencyCode: 'NZD', currencySymbol: 'NZ$', currencyName: 'New Zealand Dollar', locale: 'en-NZ' },

  // Europe
  { country: 'United Kingdom', iso2: 'GB', region: 'Europe', currencyCode: 'GBP', currencySymbol: '£', currencyName: 'British Pound Sterling', locale: 'en-GB' },
  { country: 'Germany', iso2: 'DE', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'France', iso2: 'FR', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'Italy', iso2: 'IT', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'Spain', iso2: 'ES', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'Netherlands', iso2: 'NL', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'Ireland', iso2: 'IE', region: 'Europe', currencyCode: 'EUR', currencySymbol: '€', currencyName: 'Euro', locale: 'en-IE' },
  { country: 'Switzerland', iso2: 'CH', region: 'Europe', currencyCode: 'CHF', currencySymbol: 'CHF', currencyName: 'Swiss Franc', locale: 'en-CH' },
  { country: 'Sweden', iso2: 'SE', region: 'Europe', currencyCode: 'SEK', currencySymbol: 'kr', currencyName: 'Swedish Krona', locale: 'sv-SE' },
  { country: 'Norway', iso2: 'NO', region: 'Europe', currencyCode: 'NOK', currencySymbol: 'kr', currencyName: 'Norwegian Krone', locale: 'nb-NO' },
  { country: 'Denmark', iso2: 'DK', region: 'Europe', currencyCode: 'DKK', currencySymbol: 'kr', currencyName: 'Danish Krone', locale: 'da-DK' },
  { country: 'Poland', iso2: 'PL', region: 'Europe', currencyCode: 'PLN', currencySymbol: 'zł', currencyName: 'Polish Zloty', locale: 'pl-PL' },

  // North America
  { country: 'United States', iso2: 'US', region: 'North America', currencyCode: 'USD', currencySymbol: '$', currencyName: 'US Dollar', locale: 'en-US' },
  { country: 'Canada', iso2: 'CA', region: 'North America', currencyCode: 'CAD', currencySymbol: 'C$', currencyName: 'Canadian Dollar', locale: 'en-CA' },
  { country: 'Mexico', iso2: 'MX', region: 'North America', currencyCode: 'MXN', currencySymbol: 'MX$', currencyName: 'Mexican Peso', locale: 'es-MX' },

  // South America
  { country: 'Brazil', iso2: 'BR', region: 'South America', currencyCode: 'BRL', currencySymbol: 'R$', currencyName: 'Brazilian Real', locale: 'pt-BR' },
  { country: 'Argentina', iso2: 'AR', region: 'South America', currencyCode: 'ARS', currencySymbol: 'AR$', currencyName: 'Argentine Peso', locale: 'es-AR' },
  { country: 'Chile', iso2: 'CL', region: 'South America', currencyCode: 'CLP', currencySymbol: 'CL$', currencyName: 'Chilean Peso', locale: 'es-CL', zeroDecimal: true },
  { country: 'Colombia', iso2: 'CO', region: 'South America', currencyCode: 'COP', currencySymbol: 'CO$', currencyName: 'Colombian Peso', locale: 'es-CO', zeroDecimal: true },
  { country: 'Peru', iso2: 'PE', region: 'South America', currencyCode: 'PEN', currencySymbol: 'S/', currencyName: 'Peruvian Sol', locale: 'es-PE' },

  // Middle East & Africa
  { country: 'United Arab Emirates', iso2: 'AE', region: 'Middle East & Africa', currencyCode: 'AED', currencySymbol: 'AED', currencyName: 'UAE Dirham', locale: 'en-AE' },
  { country: 'Saudi Arabia', iso2: 'SA', region: 'Middle East & Africa', currencyCode: 'SAR', currencySymbol: 'SAR', currencyName: 'Saudi Riyal', locale: 'en-SA' },
  { country: 'South Africa', iso2: 'ZA', region: 'Middle East & Africa', currencyCode: 'ZAR', currencySymbol: 'R', currencyName: 'South African Rand', locale: 'en-ZA' },
  { country: 'Egypt', iso2: 'EG', region: 'Middle East & Africa', currencyCode: 'EGP', currencySymbol: 'E£', currencyName: 'Egyptian Pound', locale: 'en-EG' },
  { country: 'Nigeria', iso2: 'NG', region: 'Middle East & Africa', currencyCode: 'NGN', currencySymbol: '₦', currencyName: 'Nigerian Naira', locale: 'en-NG' },
  { country: 'Israel', iso2: 'IL', region: 'Middle East & Africa', currencyCode: 'ILS', currencySymbol: '₪', currencyName: 'Israeli New Shekel', locale: 'en-IL' },
  { country: 'Qatar', iso2: 'QA', region: 'Middle East & Africa', currencyCode: 'QAR', currencySymbol: 'QAR', currencyName: 'Qatari Riyal', locale: 'en-QA' },
];

export const FALLBACK_GBP_RATES: Record<string, number> = {
  GBP: 1.0,
  INR: 107.45,
  USD: 1.27,
  EUR: 1.18,
  JPY: 195.8,
  AUD: 1.94,
  SGD: 1.7,
  CNY: 9.18,
  KRW: 1765.0,
  IDR: 20150.0,
  THB: 43.8,
  MYR: 5.65,
  NZD: 2.13,
  CHF: 1.12,
  SEK: 13.55,
  NOK: 13.95,
  DKK: 8.8,
  PLN: 5.12,
  CAD: 1.77,
  MXN: 25.4,
  BRL: 7.35,
  ARS: 1275.0,
  CLP: 1225.0,
  COP: 5520.0,
  PEN: 4.78,
  AED: 4.66,
  SAR: 4.76,
  ZAR: 22.85,
  EGP: 62.5,
  NGN: 2090.0,
  ILS: 4.74,
  QAR: 4.62,
};

export function getCountriesForRegion(region: GlobalRegion): CountryCurrencyConfig[] {
  return COUNTRY_CURRENCY_CATALOG.filter((item) => item.region === region);
}

export function getCountryConfig(countryName: string): CountryCurrencyConfig {
  const found = COUNTRY_CURRENCY_CATALOG.find(
    (item) => item.country.toLowerCase() === countryName.trim().toLowerCase()
  );
  return found || COUNTRY_CURRENCY_CATALOG[0];
}

export function isValidRegion(region: string): region is GlobalRegion {
  return GLOBAL_REGIONS.includes(region as GlobalRegion);
}

/**
 * Single-hop conversion strictly from canonical base GBP to the target currency.
 * Prevents double conversion and guarantees identical output for countries sharing a currency (e.g. EUR).
 */
export function convertFromGBP(
  amountGBP: number,
  currencyCode: string,
  rates: Record<string, number>
): number {
  if (!Number.isFinite(amountGBP)) return 0;
  if (currencyCode === CANONICAL_BASE_CURRENCY) return amountGBP;
  const rate = rates[currencyCode] ?? FALLBACK_GBP_RATES[currencyCode] ?? 1.0;
  return amountGBP * rate;
}
