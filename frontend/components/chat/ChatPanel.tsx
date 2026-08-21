import { Send } from "lucide-react";
import { AgentActivity } from "./AgentActivity";

export function ChatPanel() {
  return (
    <section className="chatPanel">
      <div className="chatScroll">
        <div className="message user">
          <pre>Find rooms near Clementi above S$1,000.</pre>
        </div>
        <div className="message agent">
          <pre>The maximum monthly rent is missing. What is your upper budget?</pre>
        </div>
        <div className="message user">
          <pre>Up to S$1,400. Cooking is required, and visitors would be preferred.</pre>
        </div>
        <div className="message agent">
          <pre>{`Got it.
- Area: Clementi, West Coast, Clementi New Town
- Monthly rent: S$1,000-S$1,400
- Cooking: required
- Visitors: preferred

9 approved listings match the basic requirements.
I will check living conditions with 5 authorized contacts.`}</pre>
        </div>
        <div className="message agent">
          <pre>{`Questions to confirm:
- Utility fee
- Laundry frequency
- Fridge usage
- Shared bathroom count
- Availability
- Additional room photos`}</pre>
        </div>
      </div>
      <AgentActivity />
      <form className="composer">
        <input aria-label="Message" placeholder="Ask about area, budget, move-in date, or living rules" />
        <button className="primary" type="button" aria-label="Send message">
          <Send size={16} />
        </button>
      </form>
    </section>
  );
}
