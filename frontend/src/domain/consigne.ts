export type ConsigneVariant =
  | "seismic"
  | "fire"
  | "flood"
  | "gas"
  | "storm"
  | "heat"
  | "road";

export type Consigne = {
  id: number;
  risk: string;
  intro: string;
  steps: string[];
  variant: ConsigneVariant;
};
