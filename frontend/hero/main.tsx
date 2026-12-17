import React from "react";
import { createRoot } from "react-dom/client";
import { AnimatedMarqueeHero } from "@/components/ui/hero-3";
import "./hero.css";
const root = document.getElementById("hero-root");
if (root) {
  const images = JSON.parse(root.dataset.images || "[]") as {src:string;alt:string}[];
  createRoot(root).render(<AnimatedMarqueeHero
    tagline={`${root.dataset.shop || "Ruang Pangkas"} · Booking & grooming`}
    title={<>Potong rambut<br />tanpa antre.</>}
    description="Booking online atau walk-in. Pilih jam, datang tepat waktu, langsung dilayani."
    ctaText="Booking Sekarang" ctaHref={root.dataset.booking || "/book"}
    images={images.map(image => image.src)} imageAlts={images.map(image => image.alt)} />);
}
