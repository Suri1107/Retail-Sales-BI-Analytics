export interface NormalizedCountryMatch {
  isoNumeric: string | null;
  isoAlpha3: string | null;
  canonicalName: string;
}

export interface ContinentPreset {
  id:
    | 'WORLD'
    | 'NORTH_AMERICA'
    | 'SOUTH_AMERICA'
    | 'EUROPE'
    | 'AFRICA'
    | 'ASIA'
    | 'OCEANIA'
    | 'ANTARCTICA';
  label: string;
  lonLat: [number, number];
  zoom: number;
}

export const CONTINENT_PRESETS: ContinentPreset[] = [
  { id: 'WORLD', label: 'World (All 7 Continents)', lonLat: [12, 12], zoom: 1 },
  { id: 'NORTH_AMERICA', label: 'North America', lonLat: [-98, 44], zoom: 2.3 },
  { id: 'SOUTH_AMERICA', label: 'South America', lonLat: [-60, -18], zoom: 2.5 },
  { id: 'EUROPE', label: 'Europe', lonLat: [14, 52], zoom: 3.7 },
  { id: 'AFRICA', label: 'Africa', lonLat: [20, 3], zoom: 2.3 },
  { id: 'ASIA', label: 'Asia', lonLat: [92, 34], zoom: 2.2 },
  { id: 'OCEANIA', label: 'Oceania', lonLat: [138, -25], zoom: 3.0 },
  { id: 'ANTARCTICA', label: 'Antarctica', lonLat: [0, -74], zoom: 2.0 },
];

// Canonical ISO 3166-1 numeric & Alpha-3 lookup covering Online Retail + global markets
const COUNTRY_ISO_TABLE: Array<{
  isoNumeric: string;
  isoAlpha3: string;
  canonicalName: string;
  aliases: string[];
}> = [
  { isoNumeric: '826', isoAlpha3: 'GBR', canonicalName: 'United Kingdom', aliases: ['united kingdom', 'uk', 'great britain', 'britain', 'england', 'scotland', 'wales'] },
  { isoNumeric: '840', isoAlpha3: 'USA', canonicalName: 'United States', aliases: ['united states', 'united states of america', 'usa', 'us', 'u.s.a.', 'u.s.'] },
  { isoNumeric: '356', isoAlpha3: 'IND', canonicalName: 'India', aliases: ['india', 'bharat'] },
  { isoNumeric: '276', isoAlpha3: 'DEU', canonicalName: 'Germany', aliases: ['germany', 'deutschland'] },
  { isoNumeric: '250', isoAlpha3: 'FRA', canonicalName: 'France', aliases: ['france'] },
  { isoNumeric: '372', isoAlpha3: 'IRL', canonicalName: 'Ireland', aliases: ['ireland', 'eire', 'republic of ireland'] },
  { isoNumeric: '724', isoAlpha3: 'ESP', canonicalName: 'Spain', aliases: ['spain', 'espana'] },
  { isoNumeric: '528', isoAlpha3: 'NLD', canonicalName: 'Netherlands', aliases: ['netherlands', 'the netherlands', 'holland'] },
  { isoNumeric: '056', isoAlpha3: 'BEL', canonicalName: 'Belgium', aliases: ['belgium'] },
  { isoNumeric: '756', isoAlpha3: 'CHE', canonicalName: 'Switzerland', aliases: ['switzerland'] },
  { isoNumeric: '620', isoAlpha3: 'PRT', canonicalName: 'Portugal', aliases: ['portugal'] },
  { isoNumeric: '036', isoAlpha3: 'AUS', canonicalName: 'Australia', aliases: ['australia'] },
  { isoNumeric: '578', isoAlpha3: 'NOR', canonicalName: 'Norway', aliases: ['norway'] },
  { isoNumeric: '380', isoAlpha3: 'ITA', canonicalName: 'Italy', aliases: ['italy'] },
  { isoNumeric: '246', isoAlpha3: 'FIN', canonicalName: 'Finland', aliases: ['finland'] },
  { isoNumeric: '208', isoAlpha3: 'DNK', canonicalName: 'Denmark', aliases: ['denmark'] },
  { isoNumeric: '752', isoAlpha3: 'SWE', canonicalName: 'Sweden', aliases: ['sweden'] },
  { isoNumeric: '040', isoAlpha3: 'AUT', canonicalName: 'Austria', aliases: ['austria'] },
  { isoNumeric: '392', isoAlpha3: 'JPN', canonicalName: 'Japan', aliases: ['japan'] },
  { isoNumeric: '616', isoAlpha3: 'POL', canonicalName: 'Poland', aliases: ['poland'] },
  { isoNumeric: '376', isoAlpha3: 'ISR', canonicalName: 'Israel', aliases: ['israel'] },
  { isoNumeric: '124', isoAlpha3: 'CAN', canonicalName: 'Canada', aliases: ['canada'] },
  { isoNumeric: '300', isoAlpha3: 'GRC', canonicalName: 'Greece', aliases: ['greece'] },
  { isoNumeric: '352', isoAlpha3: 'ISL', canonicalName: 'Iceland', aliases: ['iceland'] },
  { isoNumeric: '196', isoAlpha3: 'CYP', canonicalName: 'Cyprus', aliases: ['cyprus'] },
  { isoNumeric: '784', isoAlpha3: 'ARE', canonicalName: 'United Arab Emirates', aliases: ['united arab emirates', 'uae', 'u.a.e.'] },
  { isoNumeric: '682', isoAlpha3: 'SAU', canonicalName: 'Saudi Arabia', aliases: ['saudi arabia'] },
  { isoNumeric: '422', isoAlpha3: 'LBN', canonicalName: 'Lebanon', aliases: ['lebanon'] },
  { isoNumeric: '076', isoAlpha3: 'BRA', canonicalName: 'Brazil', aliases: ['brazil'] },
  { isoNumeric: '710', isoAlpha3: 'ZAF', canonicalName: 'South Africa', aliases: ['south africa', 'rsa'] },
  { isoNumeric: '203', isoAlpha3: 'CZE', canonicalName: 'Czechia', aliases: ['czech republic', 'czechia'] },
  { isoNumeric: '440', isoAlpha3: 'LTU', canonicalName: 'Lithuania', aliases: ['lithuania'] },
  { isoNumeric: '156', isoAlpha3: 'CHN', canonicalName: 'China', aliases: ['china'] },
  { isoNumeric: '410', isoAlpha3: 'KOR', canonicalName: 'South Korea', aliases: ['south korea', 'korea', 'republic of korea'] },
  { isoNumeric: '484', isoAlpha3: 'MEX', canonicalName: 'Mexico', aliases: ['mexico'] },
  { isoNumeric: '032', isoAlpha3: 'ARG', canonicalName: 'Argentina', aliases: ['argentina'] },
  { isoNumeric: '152', isoAlpha3: 'CHL', canonicalName: 'Chile', aliases: ['chile'] },
  { isoNumeric: '170', isoAlpha3: 'COL', canonicalName: 'Colombia', aliases: ['colombia'] },
  { isoNumeric: '554', isoAlpha3: 'NZL', canonicalName: 'New Zealand', aliases: ['new zealand'] },
  { isoNumeric: '360', isoAlpha3: 'IDN', canonicalName: 'Indonesia', aliases: ['indonesia'] },
  { isoNumeric: '458', isoAlpha3: 'MYS', canonicalName: 'Malaysia', aliases: ['malaysia'] },
  { isoNumeric: '764', isoAlpha3: 'THA', canonicalName: 'Thailand', aliases: ['thailand'] },
  { isoNumeric: '704', isoAlpha3: 'VNM', canonicalName: 'Vietnam', aliases: ['vietnam', 'viet nam'] },
  { isoNumeric: '608', isoAlpha3: 'PHL', canonicalName: 'Philippines', aliases: ['philippines'] },
  { isoNumeric: '643', isoAlpha3: 'RUS', canonicalName: 'Russia', aliases: ['russia', 'russian federation'] },
  { isoNumeric: '792', isoAlpha3: 'TUR', canonicalName: 'Turkey', aliases: ['turkey', 'turkiye'] },
  { isoNumeric: '818', isoAlpha3: 'EGY', canonicalName: 'Egypt', aliases: ['egypt'] },
  { isoNumeric: '566', isoAlpha3: 'NGA', canonicalName: 'Nigeria', aliases: ['nigeria'] },
  { isoNumeric: '404', isoAlpha3: 'KEN', canonicalName: 'Kenya', aliases: ['kenya'] },
  { isoNumeric: '010', isoAlpha3: 'ATA', canonicalName: 'Antarctica', aliases: ['antarctica'] },
  // Microstates / territories with ISO codes (may not appear in 110m geometry)
  { isoNumeric: '702', isoAlpha3: 'SGP', canonicalName: 'Singapore', aliases: ['singapore'] },
  { isoNumeric: '344', isoAlpha3: 'HKG', canonicalName: 'Hong Kong', aliases: ['hong kong', 'hong kong sar'] },
  { isoNumeric: '470', isoAlpha3: 'MLT', canonicalName: 'Malta', aliases: ['malta'] },
  { isoNumeric: '048', isoAlpha3: 'BHR', canonicalName: 'Bahrain', aliases: ['bahrain'] },
  { isoNumeric: '831', isoAlpha3: 'GGY', canonicalName: 'Channel Islands', aliases: ['channel islands'] },
];

const ALIAS_INDEX = new Map<string, NormalizedCountryMatch>();
for (const entry of COUNTRY_ISO_TABLE) {
  const match: NormalizedCountryMatch = {
    isoNumeric: entry.isoNumeric,
    isoAlpha3: entry.isoAlpha3,
    canonicalName: entry.canonicalName,
  };
  ALIAS_INDEX.set(entry.canonicalName.toLowerCase(), match);
  ALIAS_INDEX.set(entry.isoAlpha3.toLowerCase(), match);
  ALIAS_INDEX.set(entry.isoNumeric, match);
  for (const alias of entry.aliases) {
    ALIAS_INDEX.set(alias.toLowerCase(), match);
  }
}

export function normalizeCountryName(rawName: string): NormalizedCountryMatch {
  const cleaned = (rawName || '').trim();
  const key = cleaned.toLowerCase();
  const found = ALIAS_INDEX.get(key);
  if (found) {
    return found;
  }
  return {
    isoNumeric: null,
    isoAlpha3: null,
    canonicalName: cleaned,
  };
}
