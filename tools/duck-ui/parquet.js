// Only for small, trusted in-memory tutorial data. No URL or file handles.
import { parquetWriteBuffer } from 'hyparquet-writer';
import { parquetReadObjects } from 'hyparquet';

self.museumParquet = {
  write(columns, rows) {
    const columnData = columns.map((name, i) => ({
      name, data: rows.map(row => name === 'uid' ? BigInt(row[i]) : name === 'pay_month' ? new Date(row[i]) : row[i]),
      type: name === 'uid' ? 'INT64' : name === 'user_name' ? 'STRING' : name === 'pay_month' ? 'TIMESTAMP' : 'INT32'
    }));
    return parquetWriteBuffer({columnData});
  },
  read(file) { return parquetReadObjects({file}); }
};
