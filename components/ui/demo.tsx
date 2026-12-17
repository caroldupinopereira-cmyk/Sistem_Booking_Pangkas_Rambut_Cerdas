import { AnimatedMarqueeHero } from "@/components/ui/hero-3";
import LoaderGrid from "@/components/ui/loader-grid";
import { BeamsBackground } from "@/components/ui/beams-background";

export function BeamsBackgroundDemo() {
  return <div style={{ position: "relative", height: "100svh" }}><BeamsBackground /></div>;
}

export function LoaderDemo() {
  return <LoaderGrid />;
}

export default function AnimatedHeroDemo() {
  return <AnimatedMarqueeHero
    tagline="Ruang Pangkas · Booking & grooming"
    title={<>Potong rambut<br />tanpa antre.</>}
    description="Pilih layanan, kapster, dan jadwal yang sesuai dengan waktumu."
    ctaText="Booking Sekarang" ctaHref="/book"
    images={[
      "/static/hero/images/1622296089863-eb7fc530daa8.jpg",
      "/static/hero/images/1622287162716-f311baa1a2b8.jpg",
      "/static/hero/images/1621605815971-fbc98d665033.jpg",
      "/static/hero/images/1599351431202-1e0f0137899a.jpg",
    ]} />;
}
