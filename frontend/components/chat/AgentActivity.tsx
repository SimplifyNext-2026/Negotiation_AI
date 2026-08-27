import { ImportState } from "../../services/types";

export function AgentActivity({
  importState,
  chatActivities = []
}: {
  importState: ImportState;
  chatActivities?: string[];
}) {
  if (importState.status === "loading") {
    return (
      <aside className="activity" aria-live="polite">
        <h2>Agent activity</h2>
        <p>Loading approved listings...</p>
      </aside>
    );
  }

  if (importState.status === "error") {
    return (
      <aside className="activity" aria-live="assertive">
        <h2>Agent activity</h2>
        <p className="activityError">Import failed: {importState.message}</p>
      </aside>
    );
  }

  const { summary } = importState;
  const activities = [
    `${summary.row_count} approved CSV rows received`,
    `${summary.valid_row_count} listings validated`,
    `${summary.contact_count} contact records loaded`,
    `${summary.consent_count} consent records attached`,
    summary.consents_attached
      ? "Consent attached for every listing"
      : "Some listings are missing consent"
  ];

  return (
    <aside className="activity" aria-live="polite">
      <h2>Agent activity</h2>
      <ul>
        {activities.map((activity) => (
          <li key={activity}>{activity}</li>
        ))}
        {summary.invalid_row_count > 0 ? (
          <li className="activityWarning">
            {summary.invalid_row_count} invalid rows skipped - {summary.validation_errors.length} validation errors
          </li>
        ) : null}
        {chatActivities.map((activity) => (
          <li key={activity}>{activity}</li>
        ))}
      </ul>
    </aside>
  );
}
