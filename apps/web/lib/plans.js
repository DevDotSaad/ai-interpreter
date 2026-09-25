// Plans exactly as PRD §12 states them. Provisional by the PRD's own words:
// "Before launch, calculate real cost per conversation minute for each pipeline
// and target a healthy margin."
//
// There is NO plan or subscription table yet, so everyone is on Free. That gap
// is recorded in ADR 0005 rather than papered over with an invented column.
export const PLANS = {
  free:     { name: 'Free',     price: '$0',          minutes: 30 },
  personal: { name: 'Personal', price: '$6.99/month', minutes: 300 },
  plus:     { name: 'Plus',     price: '$14.99/month', minutes: 900 },
  pro:      { name: 'Pro',      price: '$29.99/month', minutes: 2000 },
};
export const DEFAULT_PLAN = 'free';
