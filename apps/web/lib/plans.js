// Plans exactly as PRD §12 states them, including the wording of what each
// includes. Provisional by the PRD's own words: "Before launch, calculate real
// cost per conversation minute for each pipeline and target a healthy margin."
//
// There is NO plan or subscription table yet, so everyone is on Free. That gap
// is recorded in ADR 0005 rather than papered over with an invented column.
export const PLANS = {
  free: {
    name: 'Free', price: '$0', minutes: 30,
    includes: 'About 30 cloud conversation minutes a month. Local captions and '
            + 'translation can be more generous, because they cost nothing to run.',
  },
  personal: {
    name: 'Personal', price: '$6.99/month', minutes: 300,
    includes: 'Approx. 300 standard conversation minutes. Voice and captions, basic history.',
  },
  plus: {
    name: 'Plus', price: '$14.99/month', minutes: 900,
    includes: 'Approx. 900 standard minutes. Priority cloud fallback, more history and settings.',
  },
  pro: {
    name: 'Pro', price: '$29.99/month', minutes: 2000,
    includes: 'Approx. 2,000 standard minutes. Priority processing, future glossary and context features.',
  },
};
export const DEFAULT_PLAN = 'free';
