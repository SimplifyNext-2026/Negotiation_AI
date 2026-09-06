import { ListingCard } from "../../services/types";

export function PhotoCarousel({ listing }: { listing: ListingCard }) {
  if (!listing.photo) {
    return (
      <div className="photo photoPlaceholder" role="img" aria-label="Property photo unavailable">
        Photo unavailable
      </div>
    );
  }
  // Bundled demo photos follow the frontend's origin, including alternate dev ports.
  const photo = listing.photo.replace(/^https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?(?=\/listing-photos\/)/, "");
  return <img className="photo" src={photo} alt={`${listing.title} room photo`} />;
}
