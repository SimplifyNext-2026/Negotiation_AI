"use client";

export type ComparisonRow = {
  rank: number; conversation_id: string; listing_id: string; listing_name: string;
  status: string; outcome: string; rent: number | null; asking_rent: number | null; rent_source: string;
  utilities: { minimum: number | null; maximum: number | null; status: string; label: string; source: string; source_message_id: string | null };
  monthly_total_min: number | null; monthly_total_max: number | null; total_is_estimated: boolean;
  lease_months: number | null; requested_lease_months: number; lease_fit: string; lease_note: string;
  move_in: string | null; requested_move_in: string | null; move_in_fit: string; move_in_note: string;
  listing_available_from: string | null; mrt_minutes: number | null;
  unresolved_conditions: string[]; ranking_reasons: string[];
};
export type Comparison = {
  rows: ComparisonRow[]; complete: boolean; completed_count: number; total_count: number;
  approval_count: number; ranking_method: string;
};
const money = (amount: number) => `S$${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
function range(minimum: number | null, maximum: number | null): string {
  if (minimum === null || maximum === null) return "Unknown";
  return minimum === maximum ? money(minimum) : `${money(minimum)}–${money(maximum)}`;
}

export function DealComparison({ comparison }: { comparison: Comparison }) {
  if (!comparison.complete) return <section className="comparisonProgress" aria-label="Comparison progress">
    <h3>Comparing your {comparison.total_count} listings</h3>
    <p role="status">{comparison.completed_count} of {comparison.total_count} negotiations finished.
      {comparison.approval_count > 0 ? ` ${comparison.approval_count} awaiting your approval below.` : " Negotiations are still running."}
    </p>
    <p>The complete comparison will appear here when all negotiations finish, including listings where no deal was found.</p>
  </section>;

  const opportunities = comparison.rows.filter(row => row.status === "DEAL_FOUND").length;
  return <section className="dealComparison" aria-label="Final listing comparison">
    <header>
      <div><p className="comparisonEyebrow">Negotiations complete</p><h3>Compare all {comparison.total_count} listings</h3></div>
      <p role="status">{opportunities} {opportunities === 1 ? "opportunity" : "opportunities"} found · {comparison.total_count} outcomes compared</p>
    </header>
    <p>{comparison.ranking_method}</p>
    <p className="comparisonCaveat">All opportunities are non-binding. Monthly totals include rent and utilities only; deposits and one-off fees are excluded. Estimates may change, and outstanding facts continue to update.</p>
    <div className="comparisonScroll" role="region" aria-label="Listing comparison table, scroll horizontally for all columns" tabIndex={0}>
      <table className="comparisonTable">
        <caption>Final outcomes, costs, conditions and ranking explanations for every negotiated listing</caption>
        <thead><tr>
          <th scope="col">Listing & outcome</th><th scope="col">Monthly rent</th><th scope="col">Utilities / month</th>
          <th scope="col">Total / month</th><th scope="col">Lease duration</th><th scope="col">Move-in compatibility</th>
          <th scope="col">Unresolved conditions</th><th scope="col">Why this rank?</th>
        </tr></thead>
        <tbody>{comparison.rows.map(row => <tr key={row.conversation_id}>
          <th scope="row"><span className="comparisonRank">#{row.rank}</span><strong>{row.listing_name}</strong>
            <span className={`comparisonOutcome ${row.status}`}>{row.outcome}</span>
            <small>{row.mrt_minutes === null ? "MRT walk unknown" : `${row.mrt_minutes} min to MRT`}</small>
          </th>
          <td data-label="Monthly rent"><strong>{row.rent === null ? "Unknown" : money(row.rent)}</strong><small>{row.rent_source}</small>
            {row.asking_rent !== null && row.rent !== row.asking_rent ? <small>Asking: {money(row.asking_rent)}</small> : null}
          </td>
          <td data-label="Utilities / month"><strong>{row.utilities.status === "included" ? "Included" : range(row.utilities.minimum, row.utilities.maximum)}</strong>
            <small>{row.utilities.label}</small>
            <small>{row.utilities.source === "BROKER_MESSAGE" ? "Source: broker reply" : "Source: listing data"}</small>
          </td>
          <td data-label="Total / month"><strong>{range(row.monthly_total_min, row.monthly_total_max)}</strong>
            <small>{row.monthly_total_max === null ? "Rent + unknown utilities" : row.total_is_estimated ? "Estimated monthly total" : "Rent + utilities"}</small>
            {row.status !== "DEAL_FOUND" ? <small>Reference cost; no confirmed deal</small> : null}
          </td>
          <td data-label="Lease duration"><strong>{row.lease_months === null ? "Unconfirmed" : `${row.lease_months} months`}</strong>
            <small>Requested: {row.requested_lease_months} months</small><p>{row.lease_note}</p>
          </td>
          <td data-label="Move-in compatibility"><strong>{row.move_in ?? "Unconfirmed"}</strong><small>Requested: {row.requested_move_in ?? "Not specified"}</small>
            <p>{row.move_in_note}</p>{!row.move_in && row.listing_available_from ? <small>Listing availability: {row.listing_available_from} (not broker-confirmed)</small> : null}
          </td>
          <td data-label="Unresolved conditions">{row.unresolved_conditions.length ? <ul>{row.unresolved_conditions.map(condition => <li key={condition}>{condition}</li>)}</ul> : <p>No outstanding conditions recorded.</p>}</td>
          <td data-label="Why this rank?"><ul>{row.ranking_reasons.map(reason => <li key={reason}>{reason}</li>)}</ul></td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>;
}
