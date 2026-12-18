import { Delete } from "lucide-react";

const KEYS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];

/** On-screen keyboard, so a name can be typed with the hand pointer alone. */
export default function Keyboard({ value, onChange }) {
  const type = (key) => onChange((value + key).slice(0, 40));
  return (
    <div className="gate-keyboard" aria-label="On-screen keyboard">
      {KEYS.map((row) => (
        <div key={row}>
          {[...row].map((key) => (
            <button key={key} type="button" onClick={() => type(value && !value.endsWith(" ") ? key.toLowerCase() : key)}>
              {key}
            </button>
          ))}
        </div>
      ))}
      <div>
        <button type="button" className="wide" onClick={() => type(" ")}>
          Space
        </button>
        <button type="button" aria-label="Delete letter" onClick={() => onChange(value.slice(0, -1))}>
          <Delete size={18} />
        </button>
        <button type="button" onClick={() => onChange("")}>
          Clear
        </button>
      </div>
    </div>
  );
}
