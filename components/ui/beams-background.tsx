"use client";

import { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

interface BeamsBackgroundProps {
  className?: string;
  intensity?: "subtle" | "medium" | "strong";
}

export function BeamsBackground({ className, intensity = "strong" }: BeamsBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    let width = 0;
    let height = 0;
    let frame = 0;
    let previous = 0;
    let visible = true;
    let beams: { x: number; y: number; width: number; length: number; angle: number; speed: number; opacity: number; hue: number; pulse: number }[] = [];
    const opacity = { subtle: 0.7, medium: 0.85, strong: 1 }[intensity];

    function draw(time: number) {
      if (!context) return;
      const delta = previous ? Math.min((time - previous) / 16.67, 3) : 1;
      previous = time;
      context.clearRect(0, 0, width, height);
      for (const beam of beams) {
        if (!reducedMotion) {
          beam.y -= beam.speed * delta;
          beam.pulse += 0.025 * delta;
          if (beam.y + beam.length < -100) beam.y = height + 100;
        }
        context.save();
        context.translate(beam.x, beam.y);
        context.rotate(beam.angle * Math.PI / 180);
        const alpha = beam.opacity * (0.8 + Math.sin(beam.pulse) * 0.2) * opacity;
        const gradient = context.createLinearGradient(0, 0, 0, beam.length);
        for (const [stop, strength] of [[0, 0], [0.1, 0.5], [0.4, 1], [0.6, 1], [0.9, 0.5], [1, 0]]) {
          gradient.addColorStop(stop, `hsla(${beam.hue},85%,65%,${alpha * strength})`);
        }
        context.fillStyle = gradient;
        context.fillRect(-beam.width / 2, 0, beam.width, beam.length);
        context.restore();
      }
    }

    function animate(time: number) {
      // Soft beams do not need a full-resolution redraw at 60+ FPS.
      if (!previous || time - previous >= 1000 / (width < 640 ? 20 : 30)) draw(time);
      if (visible && !reducedMotion) frame = requestAnimationFrame(animate);
    }

    function resize() {
      if (!canvas || !context) return;
      const bounds = canvas.getBoundingClientRect();
      width = bounds.width;
      height = bounds.height;
      const dpr = 0.5;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      beams = Array.from({ length: width < 640 ? 14 : 24 }, () => ({
        x: Math.random() * width * 1.5 - width * 0.25,
        y: Math.random() * height * 1.5 - height,
        width: 40 + Math.random() * 75,
        length: height * 2.5,
        angle: -35 + Math.random() * 10,
        speed: 0.6 + Math.random() * 1.2,
        opacity: 0.12 + Math.random() * 0.16,
        hue: 190 + Math.random() * 70,
        pulse: Math.random() * Math.PI * 2,
      }));
      draw(0);
    }

    resize();
    const resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(canvas);
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      restart();
    });
    function restart() {
      cancelAnimationFrame(frame);
      previous = 0;
      if (visible && !document.hidden && !reducedMotion) frame = requestAnimationFrame(animate);
    }
    function visibilityChanged() { restart(); }
    observer.observe(canvas);
    document.addEventListener("visibilitychange", visibilityChanged);
    return () => {
      cancelAnimationFrame(frame);
      resizeObserver.disconnect();
      observer.disconnect();
      document.removeEventListener("visibilitychange", visibilityChanged);
    };
  }, [intensity, reducedMotion]);

  return <div className={cn("beams-background", className)} aria-hidden="true">
    <canvas ref={canvasRef} />
    <div className="beams-overlay" />
  </div>;
}
