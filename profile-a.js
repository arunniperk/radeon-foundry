const profileA = {
  gemma: [86.3, 223.67, "Standalone Mofumofu prototype"],
  qwen4: [152.81, 174.07, "Caldera packed, DFlash2-8"],
  inkling: [151.72, 168.84, "Greedy DSpark-6"],
  glimmer: [95.84, 95.34, "EXL3, extra cache page"],
  bolt: [53.3, 83.13, "LiLiCorr-3, eight CPU layers"],
  qwen38: [72.26, 82.77, "MTP-4, 4K checkpoints"],
  compact: [77.4, 82.1, "EXL3, split 352"],
};

const profileB = {
  gemma: [225.64, "Standalone ranked MTP-3 prototype. This rate does not apply to the HTTP server."],
  qwen4: [176.38, "DFlash2-8 with 115% selection threshold. The matched Adventure test was effectively tied."],
  inkling: [182.05, "Greedy DSpark-6 at 0.65. Both matched orders gained over 9% against 0.70."],
  glimmer: [101.20, "Retained depth 15. Depth 14 did not consistently clear the 2% threshold."],
  bolt: [83.14, "LiLiCorr-3 with eight CPU expert layers. No repeatable improvement."],
  qwen38: [82.71, "MTP-4 at 0.5. Lowering the minimum did not consistently improve throughput."],
  compact: [88.84, "Split 352. Starting VRAM varied by 504 MiB; this gain is unconfirmed."],
};
