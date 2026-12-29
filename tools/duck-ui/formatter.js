import {formatDialect, duckdb} from 'sql-formatter';

export function formatQuery(text) {
  if (!text.trim()) throw Error('请先输入 SQL');
  if (text.length > 12000) throw Error('暂不格式化超过 12000 字符的代码');
  return formatDialect(text, {dialect: duckdb, tabWidth: 2, keywordCase: 'preserve'});
}
