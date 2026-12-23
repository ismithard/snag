import { useEffect, useState, type InputHTMLAttributes } from "react";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number | null | undefined;
  /** Called with the parsed number, or null while the field is empty. */
  onChange: (value: number | null) => void;
  /** Allow a decimal point (prices, fee %). */
  decimal?: boolean;
};

const parse = (text: string) => (text === "" || text === "." ? null : Number(text));

/**
 * A number field that keeps what you typed. A plain <input type="number"> bound to
 * Number(value) turns an emptied field into 0, so typing "50" afterwards reads "050".
 * Here the text is the source of truth while editing; the number goes up to the parent.
 */
export function NumberInput({ value, onChange, decimal = true, onBlur, ...rest }: Props) {
  const [text, setText] = useState(value == null ? "" : String(value));

  // Follow outside changes (e.g. picking a platform resets the fee), but not our own echoes.
  useEffect(() => {
    setText((cur) => (parse(cur) === (value ?? null) ? cur : value == null ? "" : String(value)));
  }, [value]);

  return (
    <input
      {...rest}
      type="text"
      inputMode={decimal ? "decimal" : "numeric"}
      autoComplete="off"
      value={text}
      onChange={(e) => {
        let t = e.target.value.replace(decimal ? /[^\d.]/g : /\D/g, "");
        if (decimal) {
          const i = t.indexOf(".");
          if (i !== -1) t = t.slice(0, i + 1) + t.slice(i + 1).replace(/\./g, "").slice(0, 2);
        }
        t = t.replace(/^0+(?=\d)/, ""); // "050" -> "50"
        setText(t);
        onChange(parse(t));
      }}
      onBlur={(e) => {
        // Left empty: show the last saved number again rather than a blank box.
        if (text === "" && value != null) setText(String(value));
        else if (text.endsWith(".")) setText(text.slice(0, -1));
        onBlur?.(e);
      }}
    />
  );
}
