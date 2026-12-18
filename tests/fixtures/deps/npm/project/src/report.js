const chalk = require("chalk");
const { pick } = require("lodash");

const warn = chalk.keyword("orange");

function report(rows) {
  const colour = chalk.supportsColor ? chalk.supportsColor.level : 0;
  return rows.map((row) => warn(JSON.stringify(pick(row, ["name", "version"]))) + (colour ? "" : "\n"));
}

module.exports = { report };
