import { CouncilLauncher } from '@/components/CouncilLauncher';
import { TaxPlannerLauncher } from '@/components/TaxPlannerLauncher';

import { FundDashboard } from '@/components/FundDashboard';

export default function Home() {
  return (
    <>
      <FundDashboard />
      <TaxPlannerLauncher />
      <CouncilLauncher />
    </>
  );
}
