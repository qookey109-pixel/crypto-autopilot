// One line over time, drawn without a library. Loaded before the scripts that use it.

function chartTicks(low, high, divisions) {
  const rough = (high - low) / divisions;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map(factor => factor * power).find(value => value >= rough);
  const ticks = [];
  // Adding 0 turns a negative zero into 0.
  for (let value = Math.ceil(low / step) * step + 0; value <= high; value += step) ticks.push(value);
  return { ticks, digits: step >= 1 ? 0 : 2 };
}

// points: [{ atMs, value, reference?, band? }], oldest first, at least two.
// reference: a level drawn as a dashed line. References on points draw a dashed series.
// band: [low, high] on points, drawn as a shaded area behind the line.
// A dashed series or a band may cover only one unbroken part of the points.
// scale: [low, high] values that the axis must include, for charts that are compared.
// marks(point) returns "hollow", "solid" or null: a dot on the line, for example for each decision.
// describe(point) returns the bold and the plain part of the text above the chart.
function renderLineChart(root, { points, label, describe, axisTime, reference = null, scale = [], note = "", divisions = 6, marks = null }) {
  const node = (name, className, text = "") => {
    const element = document.createElement(name);
    element.className = className;
    element.textContent = text;
    return element;
  };
  const shape = (name, attributes) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
    return element;
  };

  const drawn = points.flatMap(point => [point.value, point.reference, ...(point.band || [])])
    .concat(reference, scale)
    .filter(Number.isFinite);
  // A flat line sits in the middle of a scale of one percent.
  const range = Math.max(...drawn) - Math.min(...drawn);
  const margin = range * 0.08 || Math.abs(drawn[0]) * 0.005 || 1;
  const low = Math.min(...drawn) - margin;
  const high = Math.max(...drawn) + margin;
  const start = points[0].atMs;
  const duration = points.at(-1).atMs - start || 1;
  const x = point => ((point.atMs - start) / duration) * 100;
  const y = value => ((high - value) / (high - low)) * 100;
  const path = (key, row = points) => row.map((point, index) =>
    `${index ? "L" : "M"}${x(point).toFixed(3)} ${y(point[key]).toFixed(3)}`).join(" ");

  const plot = node("div", "line-chart-plot");
  plot.tabIndex = 0;
  plot.setAttribute("role", "img");
  plot.setAttribute("aria-label", label);
  const svg = shape("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true" });
  const { ticks, digits } = chartTicks(low, high, divisions);
  for (const tick of ticks) {
    svg.append(shape("path", { class: "grid", d: `M0 ${y(tick)} H100` }));
    const text = node("span", "line-chart-tick", tick.toLocaleString("en-US", {
      minimumFractionDigits: digits, maximumFractionDigits: digits
    }));
    text.style.top = `${y(tick)}%`;
    plot.append(text);
  }
  if (reference !== null) svg.append(shape("path", { class: "reference", d: `M0 ${y(reference)} H100` }));
  const referenced = points.filter(point => Number.isFinite(point.reference));
  if (referenced.length > 1) {
    svg.append(shape("path", { class: "reference", d: path("reference", referenced) }));
  }
  const banded = points.filter(point => point.band);
  if (banded.length > 1) {
    const edge = (row, side) => row.map(point => `${x(point).toFixed(3)} ${y(point.band[side]).toFixed(3)}`);
    svg.append(shape("path", {
      class: "band", d: `M${[...edge(banded, 1), ...edge([...banded].reverse(), 0)].join(" L")} Z`
    }));
  }
  svg.append(shape("path", { class: "line", d: path("value") }));
  const cursor = node("div", "line-chart-cursor");
  const dot = node("div", "line-chart-dot");
  if (!banded.length) {
    // Dots below the line. A clipped box keeps them round, which a stretched drawing would not.
    const area = node("div", "line-chart-area");
    area.style.clipPath = `polygon(0% 100%, ${points.map(point =>
      `${x(point).toFixed(2)}% ${y(point.value).toFixed(2)}%`).join(", ")}, 100% 100%)`;
    plot.append(area);
  }
  plot.append(svg);
  for (const point of marks ? points : []) {
    const kind = marks(point);
    if (!kind) continue;
    const mark = node("i", `line-chart-mark ${kind}`);
    mark.style.left = `${x(point)}%`;
    mark.style.top = `${y(point.value)}%`;
    plot.append(mark);
  }
  plot.append(cursor, dot);

  const readout = node("p", "line-chart-readout");
  readout.setAttribute("aria-live", "polite");
  const axis = node("div", "line-chart-axis");
  axis.append(node("span", "", axisTime(start)), node("span", "", axisTime(points.at(-1).atMs)));

  let selected = points.length - 1;
  const select = index => {
    selected = Math.min(Math.max(index, 0), points.length - 1);
    const point = points[selected];
    cursor.style.left = dot.style.left = `${x(point)}%`;
    dot.style.top = `${y(point.value)}%`;
    const [strong, plain] = describe(point);
    readout.replaceChildren(node("strong", "", strong), ` ${plain}`);
  };
  plot.addEventListener("pointermove", event => {
    const box = plot.getBoundingClientRect();
    const target = start + ((event.clientX - box.left) / box.width) * duration;
    let nearest = 0;
    points.forEach((point, index) => {
      if (Math.abs(point.atMs - target) < Math.abs(points[nearest].atMs - target)) nearest = index;
    });
    select(nearest);
  });
  plot.addEventListener("pointerleave", () => select(points.length - 1));
  plot.addEventListener("keydown", event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    select(selected + step);
  });
  select(selected);
  root.replaceChildren(readout, plot, axis);
  if (note) root.append(node("p", "line-chart-note", note));
}

// A titled small chart. Several of them fill a .chart-grid.
function appendLineChart(root, title, options) {
  const chart = document.createElement("section");
  const heading = document.createElement("h4");
  heading.textContent = title;
  const body = document.createElement("div");
  body.className = "line-chart compact";
  chart.append(heading, body);
  root.append(chart);
  renderLineChart(body, { divisions: 4, ...options });
}
