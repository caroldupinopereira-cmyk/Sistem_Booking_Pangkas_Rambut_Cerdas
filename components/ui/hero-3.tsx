"use client";
import React from "react";
import { LazyMotion, domAnimation, m as motion, useReducedMotion, type Variants } from "framer-motion";
import { cn } from "@/lib/utils";
import { BeamsBackground } from "@/components/ui/beams-background";
interface AnimatedMarqueeHeroProps {
  tagline: string;
  title: React.ReactNode;
  description: string;
  ctaText: string;
  images: string[];
  ctaHref?: string;
  imageAlts?: string[];
  className?: string;
}
export const AnimatedMarqueeHero: React.FC<AnimatedMarqueeHeroProps> = ({
  tagline, title, description, ctaText, images, ctaHref = "/book", imageAlts = [], className,
}) => {
  const reducedMotion = useReducedMotion();
  const fade: Variants = {
    hidden: { opacity: 0, y: reducedMotion ? 0 : 10 },
    show: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 100, damping: 20 } },
  };
  return (
    <LazyMotion features={domAnimation} strict><section className={cn("marquee-hero relative w-full overflow-hidden text-center", className)}>
      <BeamsBackground intensity="strong" />
      <motion.div className="marquee-copy relative z-10 flex flex-col items-center"
        initial={reducedMotion ? false : "hidden"} animate="show"
        variants={{ hidden: {}, show: { transition: { staggerChildren: 0.12 } } }}>
        <motion.div variants={fade} className="marquee-tagline">{tagline}</motion.div>
        <motion.h1 variants={fade}>{typeof title === "string" ? title.split(" ").map((word, i) => (
          <motion.span key={i} variants={fade} className="inline-block">{word}&nbsp;</motion.span>
        )) : title}</motion.h1>
        <motion.p variants={fade} className="marquee-description">{description}</motion.p>
        <motion.a variants={fade} href={ctaHref} className="marquee-cta"
          whileHover={reducedMotion ? undefined : { scale: 1.05 }}
          whileTap={reducedMotion ? undefined : { scale: 0.95 }}>{ctaText}</motion.a>
      </motion.div>
      <div className="marquee-window">
        <motion.div className="marquee-track" animate={reducedMotion ? undefined : { x: ["-50%", "0%"] }}
          transition={{ ease: "linear", duration: 40, repeat: Infinity }}>
          {[0, 1].map(copy => (
            <div className="marquee-group" key={copy} aria-hidden={copy === 1 ? true : undefined}>
              {images.map((src, index) => (
                <div className="marquee-card" key={`${index}-${src}`} style={{ rotate: `${index % 2 === 0 ? -2 : 5}deg` }}>
                  <img src={src} alt={copy === 1 ? "" : imageAlts[index] || `Referensi barbershop ${index + 1}`} decoding="async" loading="lazy" width={204} height={272} />
                </div>
              ))}
            </div>
          ))}
        </motion.div>
      </div>
    </section></LazyMotion>
  );
};
