import React, { useState } from "react";

type Medicine = {
  sku: string;
  price: number;
  name?: string;
  pack_size?: number;
  unit?: string;
  active?: boolean;
  revision?: number;
};
export function Catalogue({
  rows,
  save,
}: {
  rows: Medicine[];
  save: (path: string, body: object, message: string) => void;
}) {
  const [selected, select] = useState("");
  const current = rows.find((row) => row.sku === selected);
  return (
    <details className="movement">
      <summary>
        {rows.length
          ? "Add or update a medicine"
          : "Set up your first medicine"}
      </summary>
      <label>
        Medicine to edit
        <select value={selected} onChange={(e) => select(e.target.value)}>
          <option value="">Create a new medicine</option>
          {rows.map((row) => (
            <option key={row.sku} value={row.sku}>
              {row.name || row.sku}
            </option>
          ))}
        </select>
      </label>
      <form
        key={selected + ":" + (current?.revision || 0)}
        onSubmit={(e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.currentTarget));
          if (
            !confirm(
              "Save this medicine and price? Existing confirmed orders keep their quoted price.",
            )
          )
            return;
          save(
            "catalogue",
            {
              ...data,
              price: Number(data.price),
              pack_size: Number(data.pack_size),
              active: data.active === "on",
              revision: current?.revision || 0,
            },
            "Medicine saved.",
          );
        }}
      >
        <label>
          Stock code
          <input
            name="sku"
            pattern="[A-Z0-9][A-Z0-9_-]{1,31}"
            required
            readOnly={!!current}
            defaultValue={current?.sku || ""}
          />
        </label>
        <label>
          Medicine name
          <input
            name="name"
            required
            minLength={2}
            maxLength={140}
            defaultValue={current?.name || ""}
          />
        </label>
        <label>
          Units per pack
          <input
            name="pack_size"
            type="number"
            min={1}
            max={10000}
            required
            defaultValue={current?.pack_size || 1}
          />
        </label>
        <label>
          Unit description
          <input
            name="unit"
            required
            maxLength={40}
            defaultValue={current?.unit || "tablets"}
          />
        </label>
        <label>
          Price per pack (whole rupees)
          <input
            name="price"
            type="number"
            min={1}
            max={1000000}
            required
            defaultValue={current?.price}
          />
        </label>
        <label className="choice">
          <input
            name="active"
            type="checkbox"
            defaultChecked={current?.active ?? true}
          />
          Available for new reservations
        </label>
        <button>Save medicine</button>
      </form>
    </details>
  );
}
