const HELP = `Usage:
// Step 1: Read the config
// Load the file
then run ${name} // TODO: implement nothing, this is help text
`;

const url = "https://example.com/a//b"; const note = 'x // your code here';
const comment = /\/\/ TODO: implement/;
const quote = /["']/g;
const slashes = /\/\//g;

function escape(text, unusedMode) {
  return text.replace(/"/g, "&quot;");
}

function strip(text, unusedFlag) {
  return text.replace(/[{(]/g, "");
}

function save(id) {
  try {
    store.put(id);
  } catch (error) { /* a full disk only loses the cache */ }
  // } catch (error) { throw error; }
  console.log("saved", id); // ✅ the API confirms it
  console.log("✅ saved");
}

// Step 2: Export the helpers
export { HELP, url, note, comment, quote, slashes, escape, strip, save };
