/** Backend javoblarining tiplari. */

export type Panel = "seller" | "collector" | "cashier";

export interface UserSummary {
  public_id: string;
  full_name: string;
}

export interface SellerPlace {
  market_place_code: string;
  sector_code: string;
  market_name: string;
  /** Tiyinda (1 UZS = 100 tiyin) — hech qachon float emas. */
  daily_rate: number;
}

export interface SellerContext {
  places: SellerPlace[];
  primary: SellerPlace;
}

export interface CollectorSector {
  sector_code: string;
  sector_name: string;
  market_name: string;
}

export interface CollectorContext {
  sectors: CollectorSector[];
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
  panels: Panel[];
  roles: string[];
  seller: SellerContext | null;
  collector: CollectorContext | null;
}
