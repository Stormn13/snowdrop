export interface MemberView {
  sub: string;
  displayName: string;
  city: string;
  isHost: boolean;
  status: string;
}

export interface ExclusionView {
  fromSub: string;
  toSub: string;
  fromName?: string;
  toName?: string;
}

export interface PastYear {
  year: number;
  pairCount: number;
}

export interface WishlistItem {
  title: string;
  priceInr?: number;
  link?: string;
}

export interface MyWishlist {
  city: string;
  wishlistItems: WishlistItem[];
  shippingNote: string;
  addressLine: string;
}

export interface Bottleneck {
  violatingGivers: number | null;
  availableRecipients: number | null;
  message: string;
}

export interface RuleDamageEntry {
  kind: "EXCLUSION" | "YEAR";
  fromSub?: string;
  toSub?: string;
  fromName?: string;
  toName?: string;
  year?: number;
  label: string;
  lostDraws: number | null;
}

export interface CandidateRule {
  fromSub: string;
  toSub: string;
  fromName: string;
  toName: string;
  lostDraws: number | null;
  structuralScore?: number;
}

export interface RestorableRule {
  kind: "EXCLUSION" | "YEAR";
  fromSub?: string;
  toSub?: string;
  year?: number;
  label: string;
  validDrawCount: number | null;
  countMode?: string;
  upperBound?: boolean;
}

export interface YearOptionDamage {
  year: number;
  lostDraws: number | null;
  countMode?: string;
  upperBound?: boolean;
}

export interface Analysis {
  feasible: boolean | null;
  countMode: string;
  validDrawCount: number | null;
  upperBound: boolean;
  bottleneck: Bottleneck | null;
  forcedPairCount: number;
  deadEdgeCount: number;
  decompositionMode: string;
  ruleDamage: RuleDamageEntry[];
  ruleDamageMode: string;
  candidateRules: CandidateRule[];
  rankingMode: string;
  restorableBy: RestorableRule[];
  yearOptionDamage?: YearOptionDamage[];
}

export interface ExchangeView {
  mode: "real" | "demo";
  exchangeId: string;
  name: string;
  budgetInr: number;
  shipByDate: string;
  currency: string;
  status: string;
  drawVersion: number;
  banTwoCycles: boolean;
  excludedYears: number[];
  seriesId: string;
  memberCount: number;
  boughtCount: number;
  isHost: boolean;
  mySub: string;
  members: MemberView[];
  exclusions: ExclusionView[];
  pastYears: PastYear[];
  myWishlist: MyWishlist;
  analysis: Analysis | null;
}

export interface Persona {
  sub: string;
  displayName: string;
  city: string;
  isHost: boolean;
}

export interface DemoSessionResponse {
  sessionId: string;
  expiresAt: string;
  personas: Persona[];
  exchange: ExchangeView;
}

export interface MatchData {
  receiverDisplayName: string;
  receiverCity: string;
  wishlistItems: WishlistItem[];
  shippingNote: string;
  addressLine: string;
  giftBought: boolean;
  reassigned: boolean;
  drawVersion: number;
}

export interface MatchResponse {
  exchangeName: string;
  budgetInr: number;
  shipByDate: string;
  match: MatchData;
}

export interface BlindAuditEvent {
  eventType: string;
  drawVersion: number;
  createdAt: string;
  activeCount: number;
  boughtCount: number;
  edgesFlipped: number;
  unaffectedCount: number;
  droppedCount: number;
}

export interface RoomSummary {
  exchangeId: string;
  name: string;
  status: string;
  memberCount: number;
  boughtCount: number;
  isHost: boolean;
  createdAt: string;
}

export interface MeResponse {
  sub: string;
  email: string;
  rooms: RoomSummary[];
}

export interface ReplyError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}
