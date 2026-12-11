export const pct = (v: number, d = 1) => `${(100 * v).toFixed(d)}%`;
export const eur = (v: number, d = 2) => `€${v.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
export const num = (v: number, d = 0) => v.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
