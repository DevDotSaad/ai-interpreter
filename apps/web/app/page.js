import { redirect } from 'next/navigation';
// The marketing home lands here in STEP 4; until then the product is the app.
export default function Home() { redirect('/dashboard'); }
