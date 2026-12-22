import type { ReactNode } from 'react';

/** A form problem next to its field: what is wrong and the buttons that fix it. */
export function PeriodAlert({title, children, actions}: {title: string; children: ReactNode; actions?: ReactNode}) {
  return <div role="alert" className="study-alert">
    <div className="study-alert-text"><strong>{title}</strong>{children}</div>
    {actions && <div className="study-actions">{actions}</div>}
  </div>;
}
