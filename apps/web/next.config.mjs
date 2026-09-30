/** @type {import('next').NextConfig} */
export default {
  reactStrictMode: true,
  images: {
    /* Every image on this site is a local file already produced at the size it
       is displayed: the photographs are 480x360 WebP, about 13KB each, shown in
       tiles roughly 260px wide, so 480 still covers a 2x screen.
    
       Next's optimizer had nothing left to do with them and was making things
       worse on both counts. Without the optional `sharp` package it falls back
       to a WASM encoder, which re-encoded a 14KB WebP into a 17KB JPEG and used
       enough CPU on a cold server that the page's own frames stalled - reveals
       arrived late and a screenshot request timed out.
    
       Serving the files as they are is smaller AND faster. If a future image
       needs resizing per breakpoint, add `sharp` and turn this back on. */
    unoptimized: true,
  },
};
