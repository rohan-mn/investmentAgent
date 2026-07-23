import Link from "next/link";
import { ReceiptText } from "lucide-react";

import styles from "./TaxPlannerLauncher.module.css";

export function TaxPlannerLauncher() {
  return (
    <Link className={styles.launcher} href="/tax-planner" aria-label="Open tax planner">
      <ReceiptText size={19} />
      <span>
        <small>New</small>
        Tax planner
      </span>
    </Link>
  );
}
