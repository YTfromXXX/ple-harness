/* Gem colours for the fairies. gemRed(), gemBlue(), gemGreen(), gemYellow(), gemPurple() and gemPink() are the six of the dashboard picture; gem(i) goes on past six when there are more fairies
   (the same six again, each round a little lighter, so 24 fairies still tell their rounds apart). Pure colour data; no images. */
"use strict";
const Gems = (() => {
  const make = (name, base, light, dark) => Object.freeze({ name, base, light, dark, glow: base + "99" });
  const gemRed = () => make("gemRed", "#D7263D", "#FF7A8A", "#8F1224"), gemBlue = () => make("gemBlue", "#2E6BE6", "#8FB4FF", "#173F94"),
    gemGreen = () => make("gemGreen", "#1FA76B", "#7DE0B2", "#0F6B43"), gemYellow = () => make("gemYellow", "#E8B923", "#FFE27A", "#9A7710"),
    gemPurple = () => make("gemPurple", "#8E44E0", "#C9A0FF", "#55229B"), gemPink = () => make("gemPink", "#F06EAA", "#FFB3D5", "#A8386E");
  const SIX = [gemRed, gemBlue, gemGreen, gemYellow, gemPurple, gemPink];
  const mix = (hex, k) => "#" + [1, 3, 5].map(i => Math.round(parseInt(hex.slice(i, i + 2), 16) + (255 - parseInt(hex.slice(i, i + 2), 16)) * k).toString(16).padStart(2, "0")).join("");
  function gem(i) {
    if (!Number.isInteger(i) || i < 0 || i > 999) throw new Error("fairy number 0..999");
    const g = SIX[i % 6](), round = Math.floor(i / 6);
    if (!round) return g;
    const k = Math.min(0.6, round * 0.12);
    return Object.freeze({ name: `${g.name}+${round}`, base: mix(g.base, k), light: mix(g.light, k), dark: mix(g.dark, k), glow: mix(g.base, k) + "99" });
  }
  const gradient = (g) => `radial-gradient(circle at 30% 30%, ${g.light}, ${g.base} 55%, ${g.dark})`;
  return { gemRed, gemBlue, gemGreen, gemYellow, gemPurple, gemPink, SIX, gem, gradient };
})();
if (typeof module !== "undefined") module.exports = Gems;
globalThis.Gems = Gems;
