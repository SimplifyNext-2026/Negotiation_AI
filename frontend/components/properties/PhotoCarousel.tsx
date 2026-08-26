import { ListingCard } from "../../services/types";

export function PhotoCarousel({ listing }: { listing: ListingCard }) {
  if (!listing.photo) {
    return (
      <div className="photo photoPlaceholder" role="img" aria-label="Property photo unavailable">
        Photo unavailable
      </div>
    );
  }
  return <img className="photo" src={listing.photo} alt={`${listing.title} room photo`} />;
}
