"use strict";

const { writeFileSync } = require("node:fs");
const { join } = require("node:path");
const { icons } = require("@iconify-json/gravity-ui/icons.json");

const symbols = {
  grid: "layout-cells",
  box: "cube",
  users: "persons",
  clipboard: "list-check",
  search: "magnifier",
  close: "xmark",
  plus: "plus",
  logout: "arrow-right-from-square",
  "right-arrow": "arrow-right",
  available: "circle-check",
};

const lines = Object.entries(symbols).map(([id, name]) => {
  const icon = icons[name];
  if (!icon) throw new Error(`Ikon Gravity UI tidak ditemukan: ${name}`);
  const width = icon.width ?? 16;
  const height = icon.height ?? 16;
  return `  <symbol id="${id}" viewBox="0 0 ${width} ${height}">${icon.body}</symbol>`;
});

const sprite = ['<svg xmlns="http://www.w3.org/2000/svg">', ...lines, "</svg>", ""];
writeFileSync(join(__dirname, "../static/icons.svg"), sprite.join("\n"));
