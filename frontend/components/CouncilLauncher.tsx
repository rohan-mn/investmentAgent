import Link from 'next/link';
import { ShieldCheck } from 'lucide-react';

import styles from './CouncilLauncher.module.css';

export function CouncilLauncher() {
  return (
    <Link className={styles.launcher} href="/council">
      <span className={styles.icon}>
        <ShieldCheck size={17} strokeWidth={2} />
      </span>
      <span className={styles.copy}>
        <strong>Research council</strong>
        <small>Risk · Advisor · Debate</small>
      </span>
    </Link>
  );
}
