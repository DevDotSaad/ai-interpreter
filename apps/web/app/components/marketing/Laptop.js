'use client';

import Image from 'next/image';

/**
 * The laptop, with the product's own screen in it and nothing on top of it.
 *
 * It used to have caption bubbles drifting up off the screen. They were meant
 * to show the thing working and instead covered the one picture of the product
 * on the page - the screenshot is the argument, and the decoration was sitting
 * on it. The screen is clean now, at full contrast, with a cyan glow on the
 * rim so the machine still reads as switched on.
 */
export default function Laptop() {
  return (
    <figure className="mkMachine">
      <div className="mkLid">
        <div className="mkScreen">
          <Image src="/shots/overlay-panel.png"
                 alt="The interpreter overlay during a call, showing captions in both directions."
                 width={920} height={1280} className="mkShot" priority={false} />
        </div>
      </div>
      <div className="mkBase"><span /></div>
      <figcaption className="mkMachineCap">Nothing leaves this machine.</figcaption>
    </figure>
  );
}
