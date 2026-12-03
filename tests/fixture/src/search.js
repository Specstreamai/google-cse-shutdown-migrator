const { google } = require("googleapis");
const customsearch = google.customsearch("v1");

async function search(q) {
  const res = await fetch(`https://www.googleapis.com/customsearch/v1?key=${process.env.KEY}&cx=${process.env.CX}&q=${encodeURIComponent(q)}`);
  const data = await res.json();
  return { items: data.items ?? [], next: data.queries?.nextPage?.[0]?.startIndex };
}
module.exports = { search };
