import localFont from "next/font/local";

export const fraunces = localFont({
  src: "./fraunces.woff2",
  weight: "600",
  variable: "--face-display",
  display: "swap",
  adjustFontFallback: "Times New Roman",
});

export const manrope = localFont({
  src: "./manrope.woff2",
  weight: "400 650",
  variable: "--face-interface",
  display: "swap",
});
