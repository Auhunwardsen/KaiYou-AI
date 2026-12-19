# Windows GPU video verification

Everything below was measured on one test PC, not a target spec. The test PC has an NVIDIA GeForce RTX 3080 with 10,240 MiB of VRAM and driver 621.47, as reported by `nvidia-smi`. The isolated FFmpeg executable was the Windows 9.0.2 Gyan essentials build. It listed CUDA, DXVA2, D3D11VA, D3D12VA, QSV, VAAPI and AMF as compiled acceleration methods. The render checks exercised CUDA and NVIDIA H.264 NVENC on this PC.

| Check | Measured result |
| --- | --- |
| FFmpeg CUDA decode, `scale_cuda`, and `h264_nvenc` encode | 1920×1080 input to 1280×720 output, H.264 High, 30 fps, 90 frames, 3.00 s, 2,130,162 bytes |
| FFmpeg render time | 4.289 s elapsed, including FFmpeg startup and PowerShell output handling. FFmpeg reported 4.107 s. |
| KaiYou `/video compress` | Automatically selected NVIDIA NVENC. Wrote a 1920×1080 H.264 High clip at 30 fps with 90 frames over 3.00 s. Output was 2,584,625 bytes, down 55% from the source. |
| KaiYou command time | 0.908 s elapsed with the hardware probe already cached. The initial probe took 0.463 s. |
| Decode verification | Both output files decoded through FFmpeg's native software H.264 decoder with `-xerror`. Each process returned exit code 0 and decoded all 90 frames. |

These timings describe individual runs on one synthetic clip. The FFmpeg command verifies GPU decode, resize and encode. The KaiYou command verifies automatic hardware selection and the application's NVENC compression path.

## Reproduce the FFmpeg check

Run from `kaiyou-app` in PowerShell with the isolated runtime layout used for verification.

```powershell
$ff = (Resolve-Path ..\..\test-runtime\python\ffmpeg.exe).Path
$dir = Join-Path (Resolve-Path ..\..\tmp).Path ("gpu-video-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $dir | Out-Null
$inputVideo = Join-Path $dir 'input.mp4'
$outputVideo = Join-Path $dir 'gpu.mp4'

nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
& $ff -hide_banner -hwaccels
& $ff -hide_banner -v error -f lavfi -i 'testsrc2=size=1920x1080:rate=30:duration=3' -c:v libx264 -preset ultrafast -pix_fmt yuv420p $inputVideo
& $ff -hide_banner -benchmark -hwaccel cuda -hwaccel_output_format cuda -i $inputVideo -vf 'scale_cuda=1280:720:format=yuv420p' -c:v h264_nvenc -preset p4 -cq 20 -an $outputVideo
& $ff -hide_banner -xerror -i $outputVideo -map '0:v:0' -f null NUL
```

The KaiYou check used the same input with `kaiyou.powertools.run("video", 'compress "<input path>"')`, the isolated runtime first on the process PATH, and a temporary `KAIYOU_HOME`. Read the command output to confirm its NVIDIA selection and decode the resulting `input_small.mp4` with the same verification command.

## KaiYou image generation on CUDA

The actual `/image` command completed on the same RTX 3080 with PyTorch 2.8.0+cu128, CUDA 12.8, Diffusers 0.35.2 and Transformers 4.56.2. KaiYou automatically selected its mid profile and the CUDA backend with float16. The test harness kept the pipeline on the GPU and directed output to a temporary folder. It registered the pinned public tiny Stable Diffusion fixture in memory and used local safetensors weights, offline model loading and built-in Diffusers classes. The harness rejected any call to `torch.load`. [Pinned tiny Stable Diffusion fixture](https://huggingface.co/bumblebee-testing/tiny-stable-diffusion/tree/f63f624ad8f785183be8b0ef38b391fe34b0594b)

```text
/image a blue cube on a white background --model tiny-sd-smoke --size 128 --steps 2 --seed 7 --drafts 1 --no-refine --now
```

The command wrote a 128×128 PNG and settings sidecar in 0.82 s from pipeline load through save. The UNet, VAE, text encoder and safety checker were on `cuda:0`. PyTorch recorded 27,657,728 bytes of peak allocated CUDA memory. Pillow verified the 45,432-byte PNG and decoded nonconstant pixels. The sidecar confirmed CUDA and seed 7. This run covered one draft with the tiny fixture. Production model quality, memory use and refinement require their own workloads.

## Full-size model follow-up

KaiYou completed one SD-Turbo fp16 draft on the RTX 3080 at 512 x 512 with two denoising steps and seed 7. The isolated harness pointed the built-in image command at a local copy of stabilityai/sd-turbo revision b261bac6fd2cf515557d5d0707481eafa0485ec2. The download verified the weight files against the repository SHA-256 metadata. The run used offline Diffusers loading with safetensors. UNet, VAE and text encoder used cuda:0. Pipeline load through file save took 2.614 seconds and PyTorch peak allocated memory was 3,841,316,352 bytes. Pillow verified the output, dimensions and nonconstant pixels. See [the generated sample](../../Screenshots/KaiYou%20-%20SD%20Turbo.png).

This result covers a single draft on this PC. The model and test dependencies stay outside the ZIP. Use /create setup to review downloads and configuration before enabling image generation in a new profile.

The subsequent production refinement check made a 512 x 512 draft and performed two image-to-image denoising steps at strength 0.40. The 640 x 640 PNG was verified with Pillow. The full run took 2.872 seconds with peak PyTorch allocation of 3,841,316,352 bytes. See [refined output](../../Screenshots/KaiYou%20-%20SD%20Turbo%20refined.png).
