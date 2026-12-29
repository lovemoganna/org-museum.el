/** Format inert SQL text with the same pinned DuckDB dialect used by the editor. */
import { readFileSync } from 'node:fs';
import { formatQuery } from '../resources/labs/formatter.js';

// Reject rewrites that change lexical tokens, including quotes and comments.
// Preserve unfamiliar constructs rather than guessing how to parse them.
const token = /--[^\r\n]*|\/\*[\s\S]*?\*\/|'(?:''|[^'])*'|"(?:""|[^"])*"|[\p{L}_][\p{L}\p{N}_$]*|(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?|->>|->|::|:=|<>|!=|<=|>=|\|\||\/\/|\*\*|&&|<<|>>|[^\s]/gu;
const tokens = text => JSON.stringify(text.match(token));

function displaySql(source) {
  if (!source.trim() || source.length > 12000 || /\$(?:\w+)?\$|\\['"]|\/\*[\s\S]*?\/\*/.test(source)) return source;
  try {
    const formatted = formatQuery(source);
    // Formatting must not push runnable examples past the worker's length limit.
    if (/^\s*(select|with|values)\b/i.test(source) && source.length <= 3000 && formatted.length > 3000)
      return source;
    if (tokens(formatted) === tokens(source) && formatQuery(formatted) === formatted)
      return formatted;
  } catch { /* Unsupported SQL remains readable as authored. */ }
  return source;
}
process.stdout.write(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(displaySql)));
