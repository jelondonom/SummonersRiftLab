// Alias de los tipos generados (`pnpm gen:api`). Aquí no se define ningún campo a mano.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type ApiErrorBody = Schemas["ApiError"];
export type Champion = Schemas["Champion"];
export type ChampionDetail = Schemas["ChampionDetail"];
export type ChampionList = Schemas["ChampionList"];
export type Curve = Schemas["Curve"];
export type CurvePoint = Schemas["CurvePoint"];
export type ErrorCode = Schemas["ErrorCode"];
export type Meta = Schemas["Meta"];
export type Metric = Schemas["Metric"];
export type PlatformFilter = Schemas["PlatformFilter"];
export type Role = Schemas["Role"];
export type Segment = Schemas["Segment"];
export type SegmentInfo = Schemas["SegmentInfo"];
export type Spike = Schemas["Spike"];
export type SpikeList = Schemas["SpikeList"];
export type TierBand = Schemas["TierBand"];
