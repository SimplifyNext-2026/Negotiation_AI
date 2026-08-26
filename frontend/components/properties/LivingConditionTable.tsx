import { ListingCard } from "../../services/types";

const rows = [
  ["Cooking", "cooking"],
  ["Visitors", "visitors"],
  ["Utility fee", "utility"],
  ["Laundry", "laundry"],
  ["Fridge", "fridge"],
  ["Shared bathroom", "shared_bathroom"],
  ["Additional photo", "photos_status"]
] as const;

export function LivingConditionTable({ listing }: { listing: ListingCard }) {
  return (
    <table className="table">
      <thead>
        <tr>
          <th>Fact</th>
          <th>Value</th>
          <th>Source</th>
          <th>Confidence</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, key]) => (
          <tr key={label}>
            <td>{label}</td>
            <td>{listing[key]}</td>
            <td>{listing.answer_progress >= 7 ? "WhatsApp, 2026-08-21" : "CSV + pending reply"}</td>
            <td>{listing.answer_progress >= 7 ? "0.92-0.99" : "Pending"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
