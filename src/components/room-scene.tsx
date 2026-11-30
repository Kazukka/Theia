export function RoomScene({ active }: { active: string | undefined }) {
  return (
    <svg viewBox="0 0 720 390" className="room-scene" role="img" aria-label="Illustrated room with a smiling person ahead, a chair on the left, and a closed door on the right. Highlights follow the simulated captions.">
      <path className="room-wall" d="M0 0H720V280H0Z" />
      <path className="room-floor" d="M0 280H720V390H0Z" />
      <path className="room-line" d="M0 280H720M60 390L260 280M660 390L470 280" />
      <g className="room-window">
        <rect x="49" y="46" width="135" height="145" rx="4" />
        <path className="room-line" d="M116 46V191M49 117H184" />
        <path className="room-leaf" d="M52 186Q98 128 112 189M127 189Q155 145 181 189" />
      </g>
      <g className={`scene-object ${active === "door" ? "scene-active" : ""}`}>
        <rect className="scene-highlight" x="515" y="40" width="140" height="249" rx="8" />
        <rect className="room-door" x="531" y="54" width="108" height="226" rx="3" />
        <path className="room-line" d="M544 66H627V268H544ZM609 169H619" />
      </g>
      <g className={`scene-object ${active === "chair" ? "scene-active" : ""}`}>
        <rect className="scene-highlight" x="167" y="190" width="146" height="159" rx="8" />
        <path className="room-chair" d="M189 213Q230 205 277 213L272 278H195Z" />
        <path className="room-chair" d="M187 276H281V291H187Z" />
        <path className="room-line" d="M195 291L191 332M271 291L277 332M208 291V316M259 291V317" />
      </g>
      <g className={`scene-object ${active === "person" ? "scene-active" : ""}`}>
        <rect className="scene-highlight" x="327" y="62" width="140" height="292" rx="8" />
        <path className="room-trousers" d="M365 224H429L426 325H401L396 252L390 325H365Z" />
        <path className="room-line" d="M364 327H390M400 327H429" />
        <path className="room-shirt" d="M365 139Q396 121 428 139L451 223L430 232L418 184V236H374V184L359 233L341 225Z" />
        <ellipse className="room-skin" cx="395" cy="106" rx="30" ry="36" />
        <path className="room-hair" d="M365 104Q351 64 394 65Q431 61 428 106L417 89Q391 95 377 83Z" />
        <path className="room-line" d="M382 105H385M405 105H408M386 121Q396 130 406 120" />
      </g>
      <g><path className="room-pot" d="M666 279H711L704 321H672Z" /><path className="room-line" d="M689 279V204" /><path className="room-leaf" d="M688 244Q647 214 674 203Q696 205 688 244M691 259Q730 234 710 220Q690 218 691 259" /></g>
    </svg>
  );
}