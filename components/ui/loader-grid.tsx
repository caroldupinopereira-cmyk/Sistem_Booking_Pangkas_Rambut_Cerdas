import React from "react";
import "./loader-grid.css";

const LoaderGrid: React.FC = () => {
  return (
    <div className="loader-grid relative w-[2.5em] h-[2.5em] rotate-[165deg]" aria-hidden="true">
      <span className="beforeEl" />
      <span className="afterEl" />
    </div>
  );
};

export default LoaderGrid;
