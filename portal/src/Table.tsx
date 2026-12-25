import type { ReactNode } from "react";

interface TableProps {
  columns: string[];
  rows: ReactNode[][];
}

// The first cell of a row names it. For the roles, see OpportunityList.
export function Table({ columns, rows }: TableProps) {
  return (
    <table role="table" className="facts">
      <thead role="rowgroup">
        <tr role="row">
          {columns.map((name) => (
            <th key={name} role="columnheader" scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup">
        {rows.map(([title, ...cells], row) => (
          <tr key={row} role="row">
            <th role="rowheader" scope="row">
              {title}
            </th>
            {cells.map((cell, index) => (
              <td
                key={columns[index + 1]}
                role="cell"
                data-label={columns[index + 1]}
              >
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
