<template>
  <div class="shore-hero" aria-hidden="true">
    <img src="./shore-cover.webp" alt="" width="1440" height="1440" />
  </div>
</template>

<style scoped>
.shore-hero { position: absolute; inset: 0; overflow: hidden; }
.shore-hero img {
  position: absolute;
  top: 44%;
  right: -13%;
  width: 88%;
  height: auto;
  transform: translateY(-50%);
  mask-image: radial-gradient(ellipse 51% 50% at center, black 36%, transparent 100%);
}
@media (max-width: 1040px) {
  .shore-hero img { top: 50%; width: min(81%, 560px); right: -12%; }
}
@media (max-width: 720px) {
  .shore-hero img { width: min(81%, 350px); right: -15%; }
}
</style>
