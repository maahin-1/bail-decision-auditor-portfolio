import { Link } from "react-router-dom";
import { Card, PageHeader } from "./ui";
import { useData } from "../data";

/** The page of a feature that this build leaves out on purpose. In the public snapshot the reason is stated, not hidden, and nothing
 *  is substituted for the missing data. */
export function Omitted({ title, what }: { title: string; what: string }) {
  const { bundle } = useData();
  const snapshot = bundle.meta.public_snapshot;
  return (
    <>
      <PageHeader title={title} lead="This page is not part of this build." />
      <Card data-reveal role="status" aria-label="Why this page is empty">
        <p className="text-sm">{what}</p>
        {snapshot ? (
          <>
            <p className="mt-3 text-sm">This is the public, aggregate-only snapshot (snapshot {snapshot.snapshot_id}). It keeps counts, rates and benchmark figures
              that were measured on the project's real data, and it leaves out every per-record view. Nothing has been made up to fill the gap.</p>
            <p className="mt-3 text-sm">The aggregate pages are still available: <Link to="/case-study" className="font-medium">technical case study</Link>,{" "}
              <Link to="/experiments" className="font-medium">ML experiments</Link>, <Link to="/larger" className="font-medium">larger data set</Link>.</p>
          </>
        ) : (
          <p className="mt-3 text-sm">This build was made without it. Run <span className="num">python scripts/build_dashboard_data.py</span> with the complete inputs to include it.</p>
        )}
      </Card>
    </>
  );
}
