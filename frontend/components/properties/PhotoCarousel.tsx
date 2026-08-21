import { DemoListing } from "../../services/types";

export function PhotoCarousel({ listing }: { listing: DemoListing }) {
  return <img className="photo" src={listing.photo} alt={`${listing.title} room photo`} />;
}
