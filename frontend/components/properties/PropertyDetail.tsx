import { DemoListing } from "../../services/types";
import { LivingConditionTable } from "./LivingConditionTable";
import { WhatsAppThread } from "../whatsapp/WhatsAppThread";

export function PropertyDetail({ listing }: { listing: DemoListing }) {
  return (
    <section className="detail">
      <div className="tabs">
        <button>Overview</button>
        <button>Photos</button>
        <button>Living Conditions</button>
        <button>WhatsApp</button>
        <button>Source</button>
      </div>
      <LivingConditionTable listing={listing} />
      <h2 style={{ marginTop: 16 }}>WhatsApp</h2>
      <WhatsAppThread />
    </section>
  );
}
