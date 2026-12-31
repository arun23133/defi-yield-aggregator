"use strict";
// DEMO dashboard - sample pools mirroring data/sample_pools.json (illustrative).
const DEMO_POOLS = [
  { name: "Aave-style USDC Lending", asset: "USDC", apr: 5.2, rewardApr: 0, tvl: 850000000, audited: true, lockup: 0, vol: 1, stable: true, ilRisk: false },
  { name: "Lido-style ETH Staking", asset: "ETH", apr: 3.4, rewardApr: 0, tvl: 20000000000, audited: true, lockup: 0, vol: 55, stable: false, ilRisk: false },
  { name: "Yearn-style USDT Vault", asset: "USDT", apr: 8.9, rewardApr: 0, tvl: 45000000, audited: true, lockup: 0, vol: 1, stable: true, ilRisk: false },
  { name: "Curve-style DAI Farm", asset: "DAI", apr: 11.5, rewardApr: 0, tvl: 8000000, audited: true, lockup: 7, vol: 2, stable: true, ilRisk: true },
  { name: "QuickSwap-style MATIC LP", asset: "MATIC", apr: 24.0, rewardApr: 0, tvl: 2500000, audited: false, lockup: 30, vol: 85, stable: false, ilRisk: true },
  { name: "UnauditedFarm NewFarm APE", asset: "APE", apr: 180.0, rewardApr: 0, tvl: 300000, audited: false, lockup: 90, vol: 150, stable: false, ilRisk: true },
  { name: "Marinade-style SOL Staking", asset: "SOL", apr: 6.8, rewardApr: 0, tvl: 900000000, audited: true, lockup: 2, vol: 70, stable: false, ilRisk: false },
  { name: "Uniswap-style ETH/USDC LP", asset: "ETH", apr: 14.0, rewardApr: 2.0, tvl: 120000000, audited: true, lockup: 0, vol: 55, stable: false, ilRisk: true },
  { name: "Aave-style BTC Lending", asset: "WBTC", apr: 1.8, rewardApr: 0, tvl: 600000000, audited: true, lockup: 0, vol: 50, stable: false, ilRisk: false },
  { name: "Morpho-style USDC Vault", asset: "USDC", apr: 7.4, rewardApr: 0, tvl: 80000000, audited: true, lockup: 0, vol: 1, stable: true, ilRisk: false },
  { name: "Benqi-style AVAX Staking", asset: "AVAX", apr: 5.5, rewardApr: 0, tvl: 150000000, audited: true, lockup: 14, vol: 75, stable: false, ilRisk: false },
  { name: "Curve-style Stable LP", asset: "USDC", apr: 9.2, rewardApr: 3.1, tvl: 60000000, audited: true, lockup: 0, vol: 1, stable: true, ilRisk: true },
];
function totalApr(p) { return p.apr + (p.rewardApr || 0); }
function apyFromApr(apr) { return (Math.pow(1 + apr / 100 / 365, 365) - 1) * 100; }
const esc = (v) => String(v).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function riskScore(p) {
  let s = p.tvl >= 100000000 ? 0 : p.tvl >= 10000000 ? 10 : p.tvl >= 1000000 ? 20 : 30;
  if (!p.audited) s += 25;
  s += Math.min(p.lockup / 90, 1) * 15;
  s += Math.min(p.vol / 100, 1) * 20;
  if (!p.stable) s += 10;
  if (p.ilRisk) s += 5;
  return Math.min(s, 100);
}
function riskAdjustedApy(p) { return apyFromApr(totalApr(p)) * (1 - riskScore(p) / 200); }
function rankPools(pools, maxRisk) {
  return pools.filter(p => riskScore(p) <= maxRisk)
    .sort((a, b) => riskAdjustedApy(b) - riskAdjustedApy(a));
}
function allocate(capital, pools, maxRisk, maxPerPoolPct) {
  const cap = capital * maxPerPoolPct / 100;
  let remaining = capital;
  return rankPools(pools, maxRisk).slice(0, 5).map(p => {
    const amount = Math.max(Math.min(cap, remaining), 0);
    remaining -= amount;
    return { pool: p, amount };
  }).filter(a => a.amount > 0);
}
function render() {
  const capital = Number(document.getElementById("capital").value);
  const maxRisk = Number(document.getElementById("maxRisk").value);
  if (!Number.isFinite(capital) || capital <= 0 ||
      !Number.isFinite(maxRisk) || maxRisk < 0 || maxRisk > 100) {
    document.getElementById("summary").textContent =
      "Enter a positive capital and a max risk between 0 and 100.";
    document.getElementById("rows").innerHTML = "";
    return;
  }
  const ranked = rankPools(DEMO_POOLS, maxRisk);
  const allocations = allocate(capital, DEMO_POOLS, maxRisk, 40);
  const allocByName = {};
  allocations.forEach(a => { allocByName[a.pool.name] = a.amount; });
  document.getElementById("rows").innerHTML = ranked.map(p =>
    "<tr><td>" + esc(p.name) + "</td><td>" + esc(p.asset) + "</td><td>" + totalApr(p).toFixed(2) +
    "</td><td>" + apyFromApr(totalApr(p)).toFixed(2) + "</td><td>" + riskScore(p).toFixed(1) +
    "</td><td>" + riskAdjustedApy(p).toFixed(2) + "</td><td>" +
    (allocByName[p.name] ? allocByName[p.name].toLocaleString() : "-") + "</td></tr>").join("");
  document.getElementById("summary").textContent =
    ranked.length + " demo pools within risk limit; allocated " +
    allocations.reduce((s, a) => s + a.amount, 0).toLocaleString() + " of " + capital.toLocaleString() + ".";
  drawChart(ranked);
}
function drawChart(ranked) {
  const canvas = document.getElementById("chart");
  if (!canvas || !canvas.getContext || !ranked.length) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const max = Math.max.apply(null, ranked.map(riskAdjustedApy));
  ranked.forEach((p, i) => {
    const w = (canvas.width - 80) / ranked.length;
    const h = (riskAdjustedApy(p) / max) * (canvas.height - 60);
    ctx.fillStyle = "#2563eb";
    ctx.fillRect(50 + i * w, canvas.height - 40 - h, w - 12, h);
    ctx.fillStyle = "#333";
    ctx.fillText(p.asset, 52 + i * w, canvas.height - 22);
  });
  ctx.fillText("Risk-adjusted APY by pool (demo)", 50, 18);
}
if (typeof document !== "undefined") {
  document.getElementById("run").addEventListener("click", render);
  render();
}
if (typeof module !== "undefined") module.exports = { apyFromApr, totalApr, riskScore, riskAdjustedApy, rankPools, allocate, DEMO_POOLS };
