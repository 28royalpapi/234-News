declare module "npm:xlsx@0.18.5" {
  export interface WorkSheet {
    [cell: string]: unknown;
  }

  export interface WorkBook {
    SheetNames: string[];
    Sheets: Record<string, WorkSheet>;
  }

  export function read(
    data: Uint8Array,
    options: { type: "array"; cellDates?: boolean },
  ): WorkBook;

  export function write(
    workbook: WorkBook,
    options: { type: "array"; bookType: "xlsx" },
  ): Uint8Array | ArrayBuffer;

  export const utils: {
    sheet_to_json(
      sheet: WorkSheet,
      options: { header: 1; raw: true; defval: null },
    ): unknown[][];
    book_new(): WorkBook;
    aoa_to_sheet(rows: unknown[][]): WorkSheet;
    book_append_sheet(workbook: WorkBook, sheet: WorkSheet, name: string): void;
  };

  export const SSF: {
    parse_date_code(value: number): { y: number; m: number } | null;
  };
}
