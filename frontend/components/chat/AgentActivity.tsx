const activities = [
  "50 approved CSV listings imported",
  "50 listing links validated",
  "50 contact records loaded",
  "Consent records attached",
  "9 listings matched basic requirements",
  "5 outreach candidates selected"
];

export function AgentActivity() {
  return (
    <aside className="activity">
      <h2>Agent activity</h2>
      <ul>
        {activities.map((activity) => (
          <li key={activity}>✓ {activity}</li>
        ))}
        <li>● Contacting 5 properties through simulator</li>
      </ul>
    </aside>
  );
}
