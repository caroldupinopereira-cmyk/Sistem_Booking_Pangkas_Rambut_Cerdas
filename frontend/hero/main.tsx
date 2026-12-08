import React from "react";

import { createRoot } from "react-dom/client";

import { ImageStreamHero } from "@/components/ui/image-stream-hero";

import { Button } from "@/components/ui/button";

import "./hero.css";

const root = document.getElementById("hero-root");

if (root) {

  const images = JSON.parse(root.dataset.images || "[]") as {src:string;alt:string}[];

  createRoot(root).render(<ImageStreamHero images={images} className="hero-stage h-[100svh] min-h-[560px] w-full" speed={22}>

    <div className="hero-shade" aria-hidden="true" />

    <div className="hero-copy relative z-10">

      <span className="text-sm font-semibold uppercase tracking-widest">{root.dataset.shop} · Booking & grooming</span>

      <h1>Potong rambut<br />tanpa antre.</h1>

      <p>Booking online atau walk-in. Pilih jam, datang tepat waktu, langsung dilayani.</p>

      <div className="hero-actions">

        <Button asChild className="hero-button hero-button-primary"><a href={root.dataset.booking}>Booking Sekarang</a></Button>

        <Button asChild variant="outline" className="hero-button hero-button-secondary"><a href={root.dataset.services}>Lihat Layanan</a></Button>

      </div>

      <p className="mt-10 text-sm">Jadwal lebih terencana. Waktu kamu lebih berharga.</p>
      <a className="hero-gallery-link" href={root.dataset.gallery}>Jelajahi model rambut <span aria-hidden="true">↓</span></a>

    </div>

  </ImageStreamHero>);

}
