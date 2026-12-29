import AppKit
import ApplicationServices
import AVFoundation
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers
import Vision

/// macOS 原生媒体、本地文字识别、UI控件感知与自动化辅助工具（零第三方依赖）
/// 用法：
///   media_helper ocr <image_path>
///   media_helper ocr-boxes <image_path>
///   media_helper frames <video_path> <out_dir> <fps>
///   media_helper frames-range <video_path> <out_dir> <start_sec> <end_sec> [fps]
///   media_helper test-video <out_mp4_path> <duration_per_img_sec> <img1> <img2> ...
///   media_helper mac-permission
///   media_helper mac-request-permission
///   media_helper mac-ax-permission
///   media_helper mac-request-ax-permission
///   media_helper mac-window <bundle_id>
///   media_helper mac-resize-window <bundle_id> [width] [height]
///   media_helper mac-terminate <bundle_id> [force]
///   media_helper mac-input-state <bundle_id>
///   media_helper mac-ui-tree <bundle_id>
///   media_helper mac-click <bundle_id> <rel_x> <rel_y>
///   media_helper mac-click-abs <abs_x> <abs_y>
///   media_helper mac-press-key <bundle_id> <keycode>
///   media_helper assemble-video <manifest_json> <out_mp4_path>
@main
struct MediaHelper {
    static func main() async {
        let args = CommandLine.arguments
        guard args.count >= 2 else {
            fputs("Usage: media_helper <ocr|frames|test-video> ...\n", stderr)
            exit(1)
        }
        let cmd = args[1]
        do {
            switch cmd {
            case "ocr":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入图片路径") }
                try runOCR(imagePath: args[2], withBoxes: false)
            case "ocr-boxes":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入图片路径") }
                try runOCR(imagePath: args[2], withBoxes: true)
            case "frames":
                guard args.count >= 4 else { throw HelperError.badArgs("需要传入视频路径与输出目录") }
                let fps = args.count >= 5 ? (Double(args[4]) ?? 2.0) : 2.0
                try await runFrames(videoPath: args[2], outDir: args[3], fps: max(0.2, min(10.0, fps)))
            case "frames-range":
                guard args.count >= 6,
                      let startSec = Double(args[4]),
                      let endSec = Double(args[5]) else {
                    throw HelperError.badArgs("用法: frames-range <video_path> <out_dir> <start_sec> <end_sec> [fps]")
                }
                let fps = args.count >= 7 ? (Double(args[6]) ?? 5.0) : 5.0
                try await runFramesRange(
                    videoPath: args[2],
                    outDir: args[3],
                    startSec: startSec,
                    endSec: endSec,
                    fps: max(0.5, min(10.0, fps))
                )
            case "test-video":
                guard args.count >= 5 else { throw HelperError.badArgs("需要输出路径、每张时长及至少一张图片") }
                let secPerImg = Double(args[3]) ?? 1.5
                try await runTestVideo(outPath: args[2], secPerImg: secPerImg, imgPaths: Array(args.dropFirst(4)))
            case "mac-permission":
                try printJSON(["granted": CGPreflightScreenCaptureAccess()])
            case "mac-request-permission":
                let ok = CGRequestScreenCaptureAccess()
                try printJSON(["granted": ok])
            case "mac-ax-permission":
                try printJSON(["granted": AXIsProcessTrusted()])
            case "mac-request-ax-permission":
                let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
                try printJSON(["granted": AXIsProcessTrustedWithOptions(opts)])
            case "mac-window":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入 Bundle ID") }
                try runMacWindow(bundleId: args[2])
            case "mac-resize-window":
                guard args.count >= 3 else { throw HelperError.badArgs("用法: mac-resize-window <bundle_id> [width] [height]") }
                let tw = args.count >= 4 ? (Double(args[3]) ?? 393.0) : 393.0
                let th = args.count >= 5 ? (Double(args[4]) ?? 852.0) : 852.0
                try runMacResizeWindow(bundleId: args[2], targetW: tw, targetH: th)
            case "mac-terminate":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入 Bundle ID") }
                let forceArg = args.count >= 4 ? args[3].lowercased() : "1"
                let force = (forceArg != "0" && forceArg != "false" && forceArg != "no")
                try await runMacTerminate(bundleId: args[2], force: force)
            case "mac-input-state":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入 Bundle ID") }
                try runMacInputState(bundleId: args[2])
            case "mac-ui-tree":
                guard args.count >= 3 else { throw HelperError.badArgs("需要传入 Bundle ID") }
                try runMacUITree(bundleId: args[2])
            case "mac-click":
                guard args.count >= 5, let rx = Double(args[3]), let ry = Double(args[4]) else {
                    throw HelperError.badArgs("用法: mac-click <bundle_id> <rel_x> <rel_y>")
                }
                try await runMacClick(bundleId: args[2], relX: rx, relY: ry)
            case "mac-click-abs":
                guard args.count >= 4, let ax = Double(args[2]), let ay = Double(args[3]) else {
                    throw HelperError.badArgs("用法: mac-click-abs <abs_x> <abs_y>")
                }
                try await runMacClickAbs(absX: ax, absY: ay)
            case "mac-press-key":
                guard args.count >= 4, let code = UInt16(args[3]) else {
                    throw HelperError.badArgs("用法: mac-press-key <bundle_id> <keycode>")
                }
                try await runMacPressKey(bundleId: args[2], keyCode: code)
            case "assemble-video":
                guard args.count >= 4 else { throw HelperError.badArgs("需要传入帧清单 JSON 与输出 MP4 路径") }
                try await runAssembleVideo(manifestPath: args[2], outPath: args[3])
            default:
                throw HelperError.badArgs("未知命令: \(cmd)")
            }
        } catch {
            fputs("ERROR: \(error.localizedDescription)\n", stderr)
            exit(1)
        }
    }

    enum HelperError: LocalizedError {
        case badArgs(String)
        case failed(String)
        var errorDescription: String? {
            switch self {
            case .badArgs(let s), .failed(let s): return s
            }
        }
    }

    static func printJSON(_ obj: Any) throws {
        let data = try JSONSerialization.data(withJSONObject: obj, options: [])
        if let str = String(data: data, encoding: .utf8) {
            print(str)
        }
    }

    // MARK: - 1. 本地离线 Vision OCR（支持双路放大 ROI 兜底，防止漏检底部胶囊主按钮与顶部跳过/关闭）
    static func runOCRPass(cgImage: CGImage, usesLanguageCorrection: Bool, withBoxes: Bool) throws -> (lines: [String], boxes: [[String: Any]]) {
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .accurate
        req.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US", "ja-JP", "ko-KR", "es-ES"]
        req.usesLanguageCorrection = usesLanguageCorrection

        let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
        try handler.perform([req])

        let observations = req.results ?? []
        var lines: [String] = []
        var boxes: [[String: Any]] = []
        for obs in observations {
            if let top = obs.topCandidates(1).first {
                let s = top.string.trimmingCharacters(in: .whitespacesAndNewlines)
                if !s.isEmpty {
                    lines.append(s)
                    if withBoxes {
                        let b = obs.boundingBox
                        let cx = ((b.origin.x + b.size.width * 0.5) * 1000.0).rounded() / 1000.0
                        let cy = ((1.0 - (b.origin.y + b.size.height * 0.5)) * 1000.0).rounded() / 1000.0
                        let bw = (b.size.width * 1000.0).rounded() / 1000.0
                        let bh = (b.size.height * 1000.0).rounded() / 1000.0
                        boxes.append(["text": s, "x": cx, "y": cy, "w": bw, "h": bh])
                    }
                }
            }
        }
        return (lines, boxes)
    }

    // 双极性轮廓检测（VNDetectContoursRequest）定位深底白字或浅底深字底部圆角胶囊按钮区域
    static func detectBottomPillROIs(cgImage: CGImage) -> [CGRect] {
        let imgW = CGFloat(cgImage.width)
        let imgH = CGFloat(cgImage.height)
        guard imgW >= 160 && imgH >= 240 else { return [] }
        let ry = Int((0.76 * imgH).rounded(.down))
        let rh = max(24, Int((0.22 * imgH).rounded(.down)))
        let stripRect = CGRect(x: 0, y: ry, width: Int(imgW), height: min(Int(imgH) - ry, rh))
        guard let stripImg = cgImage.cropping(to: stripRect) else { return [] }

        var found: [CGRect] = []
        for darkOnLight in [false, true] {
            let req = VNDetectContoursRequest()
            req.detectsDarkOnLight = darkOnLight
            req.contrastAdjustment = 1.6
            req.maximumImageDimension = 512
            let handler = VNImageRequestHandler(cgImage: stripImg, options: [:])
            do {
                try handler.perform([req])
                guard let obs = req.results?.first else { continue }
                for contour in obs.topLevelContours {
                    let bb = contour.normalizedPath.boundingBox
                    // 过滤居中宽胶囊按钮（宽度占 28%~92%，高度占裁切条带 14%~72%，中心 x 在 0.28~0.72）
                    let cx = bb.origin.x + bb.size.width * 0.5
                    if bb.size.width >= 0.28 && bb.size.width <= 0.92
                        && bb.size.height >= 0.14 && bb.size.height <= 0.72
                        && cx >= 0.28 && cx <= 0.72 {
                        let px = (bb.origin.x * CGFloat(stripRect.width)).rounded(.down)
                        let py = (CGFloat(stripRect.origin.y) + (1.0 - bb.origin.y - bb.size.height) * CGFloat(stripRect.height)).rounded(.down)
                        let pw = (bb.size.width * CGFloat(stripRect.width)).rounded(.up)
                        let ph = (bb.size.height * CGFloat(stripRect.height)).rounded(.up)
                        let fullRect = CGRect(
                            x: max(0, px - 6),
                            y: max(0, py - 4),
                            width: min(imgW - max(0, px - 6), pw + 12),
                            height: min(imgH - max(0, py - 4), ph + 8)
                        )
                        if fullRect.width >= 40 && fullRect.height >= 16 {
                            let isDup = found.contains { ex in
                                abs(ex.midX - fullRect.midX) < imgW * 0.08 && abs(ex.midY - fullRect.midY) < imgH * 0.03
                            }
                            if !isDup { found.append(fullRect) }
                        }
                    }
                }
            } catch {
                continue
            }
            if found.count >= 2 { break }
        }
        return Array(found.prefix(2))
    }

    static func runOCR(imagePath: String, withBoxes: Bool = false) throws {
        let url = URL(fileURLWithPath: imagePath)
        guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let cgImage = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
            throw HelperError.failed("无法读取图片: \(imagePath)")
        }
        var (lines, boxes) = try runOCRPass(cgImage: cgImage, usesLanguageCorrection: true, withBoxes: withBoxes)

        // 双路 ROI 放大补检 + 双极性轮廓胶囊补检：若整图漏检底部按钮区 (y >= 0.78) 或顶部角标区 (y <= 0.16)
        if withBoxes && cgImage.width >= 160 && cgImage.height >= 240 {
            let imgW = CGFloat(cgImage.width)
            let imgH = CGFloat(cgImage.height)
            let missBottom = !boxes.contains(where: { (($0["y"] as? Double) ?? 0.0) >= 0.78 })
            let missTop = !boxes.contains(where: { (($0["y"] as? Double) ?? 1.0) <= 0.16 })
            var roiRects: [CGRect] = []
            if missBottom {
                roiRects.append(contentsOf: detectBottomPillROIs(cgImage: cgImage))
                let botSpan: (Double, Double) = (0.78, 0.98)
                let ry = Int((CGFloat(botSpan.0) * imgH).rounded(.down))
                let rh = max(16, Int((CGFloat(botSpan.1 - botSpan.0) * imgH).rounded(.down)))
                roiRects.append(CGRect(x: 0, y: ry, width: Int(imgW), height: min(Int(imgH) - ry, rh)))
            }
            if missTop {
                let topSpan: (Double, Double) = (0.04, 0.16)
                let ry = Int((CGFloat(topSpan.0) * imgH).rounded(.down))
                let rh = max(16, Int((CGFloat(topSpan.1 - topSpan.0) * imgH).rounded(.down)))
                roiRects.append(CGRect(x: 0, y: ry, width: Int(imgW), height: min(Int(imgH) - ry, rh)))
            }
            for rect in roiRects {
                if let cropped = cgImage.cropping(to: rect),
                   let (_, rBoxes) = try? runOCRPass(cgImage: cropped, usesLanguageCorrection: false, withBoxes: true) {
                    let xSpan = Double(rect.width) / Double(imgW)
                    let xOff = Double(rect.origin.x) / Double(imgW)
                    let ySpan = Double(rect.height) / Double(imgH)
                    let yOff = Double(rect.origin.y) / Double(imgH)
                    for rb in rBoxes {
                        guard let txt = rb["text"] as? String else { continue }
                        let lcx = (rb["x"] as? Double) ?? 0.5
                        let lcy = (rb["y"] as? Double) ?? 0.5
                        let lbw = (rb["w"] as? Double) ?? 0.0
                        let lbh = (rb["h"] as? Double) ?? 0.0
                        let fcx = ((xOff + lcx * xSpan) * 1000.0).rounded() / 1000.0
                        let fcy = ((yOff + lcy * ySpan) * 1000.0).rounded() / 1000.0
                        let fbw = ((lbw * xSpan) * 1000.0).rounded() / 1000.0
                        let fbh = ((lbh * ySpan) * 1000.0).rounded() / 1000.0
                        let isDup = boxes.contains { ex in
                            let et = (ex["text"] as? String) ?? ""
                            let exx = (ex["x"] as? Double) ?? -1.0
                            let exy = (ex["y"] as? Double) ?? -1.0
                            return et == txt && abs(exx - fcx) < 0.06 && abs(exy - fcy) < 0.04
                        }
                        if !isDup {
                            lines.append(txt)
                            boxes.append(["text": txt, "x": fcx, "y": fcy, "w": fbw, "h": fbh])
                        }
                    }
                }
            }
        }

        var out: [String: Any] = ["lines": lines, "text": lines.joined(separator: "\n")]
        if withBoxes {
            out["boxes"] = boxes
        }
        try printJSON(out)
    }

    // MARK: - 2. AVFoundation 视频按 FPS 抽帧
    static func runFrames(videoPath: String, outDir: String, fps: Double) async throws {
        let videoURL = URL(fileURLWithPath: videoPath)
        let outURL = URL(fileURLWithPath: outDir, isDirectory: true)
        try FileManager.default.createDirectory(at: outURL, withIntermediateDirectories: true)

        let asset = AVURLAsset(url: videoURL)
        let durCM = try await asset.load(.duration)
        let duration = CMTimeGetSeconds(durCM)
        guard duration.isFinite && duration > 0 else {
            throw HelperError.failed("视频时长无效: \(duration)")
        }

        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.maximumSize = CGSize(width: 1440, height: 2880)
        gen.requestedTimeToleranceBefore = CMTime(seconds: 0.08, preferredTimescale: 600)
        gen.requestedTimeToleranceAfter = CMTime(seconds: 0.08, preferredTimescale: 600)

        let step = 1.0 / fps
        var t = 0.0
        var idx = 0
        while t < duration - 0.02 {
            let cm = CMTime(seconds: t, preferredTimescale: 600)
            do {
                let (cgImg, actualTime) = try await gen.image(at: cm)
                idx += 1
                let sec = max(0.0, CMTimeGetSeconds(actualTime))
                let fname = String(format: "frame_%05d_%.2f.jpg", idx, sec)
                let dst = outURL.appendingPathComponent(fname)
                try saveJPEG(cgImg, to: dst, quality: 0.88)
            } catch {
                // 单帧解码偶发失败不中断整段视频
            }
            t += step
        }
        try printJSON(["count": idx, "duration": round(duration * 100) / 100])
    }

    // MARK: - 2b. AVFoundation 局部时间窗口高频抽帧（用于微帧延迟精测）
    static func runFramesRange(videoPath: String, outDir: String, startSec: Double, endSec: Double, fps: Double) async throws {
        let videoURL = URL(fileURLWithPath: videoPath)
        let outURL = URL(fileURLWithPath: outDir, isDirectory: true)
        try FileManager.default.createDirectory(at: outURL, withIntermediateDirectories: true)

        let asset = AVURLAsset(url: videoURL)
        let durCM = try await asset.load(.duration)
        let duration = CMTimeGetSeconds(durCM)
        guard duration.isFinite && duration > 0 else {
            throw HelperError.failed("视频时长无效: \(duration)")
        }

        let clampedFps = max(0.5, min(10.0, fps))
        let s = max(0.0, min(max(0.0, duration - 0.05), startSec))
        let e = max(s + 0.05, min(duration, endSec))

        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.maximumSize = CGSize(width: 720, height: 1440)
        gen.requestedTimeToleranceBefore = CMTime(seconds: 0.05, preferredTimescale: 600)
        gen.requestedTimeToleranceAfter = CMTime(seconds: 0.05, preferredTimescale: 600)

        let step = 1.0 / clampedFps
        var t = s
        var idx = 0
        var files: [[String: Any]] = []
        while t <= e + 0.001 && idx < 60 {
            let cm = CMTime(seconds: min(t, max(0.0, duration - 0.02)), preferredTimescale: 600)
            do {
                let (cgImg, actualTime) = try await gen.image(at: cm)
                idx += 1
                let sec = max(0.0, CMTimeGetSeconds(actualTime))
                let fname = String(format: "rf_%05d_%.2f.jpg", idx, sec)
                let dst = outURL.appendingPathComponent(fname)
                try saveJPEG(cgImg, to: dst, quality: 0.85)
                files.append(["file": fname, "t": round(sec * 100) / 100])
            } catch {
                // 单帧解码失败跳过，不中断窗口抽帧
            }
            t += step
        }
        try printJSON([
            "count": idx,
            "start": round(s * 100) / 100,
            "end": round(e * 100) / 100,
            "duration": round(duration * 100) / 100,
            "fps": clampedFps,
            "files": files,
        ])
    }

    static func saveJPEG(_ cgImg: CGImage, to url: URL, quality: CGFloat) throws {
        guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else {
            throw HelperError.failed("无法创建输出文件: \(url.path)")
        }
        let opts: [CFString: Any] = [kCGImageDestinationLossyCompressionQuality: quality]
        CGImageDestinationAddImage(dest, cgImg, opts as CFDictionary)
        if !CGImageDestinationFinalize(dest) {
            throw HelperError.failed("JPEG 写入失败: \(url.path)")
        }
    }

    // MARK: - 3. 合成多页面切换测试视频 (用于本地端到端自检)
    static func runTestVideo(outPath: String, secPerImg: Double, imgPaths: [String]) async throws {
        let outURL = URL(fileURLWithPath: outPath)
        try? FileManager.default.removeItem(at: outURL)

        var images: [CGImage] = []
        for p in imgPaths {
            if let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: p) as CFURL, nil),
               let img = CGImageSourceCreateImageAtIndex(src, 0, nil) {
                images.append(img)
            }
        }
        guard let first = images.first else {
            throw HelperError.failed("没有有效的输入图片")
        }
        // 保证宽高为偶数（H.264 编码要求）
        let w = (first.width / 2) * 2
        let h = (first.height / 2) * 2

        let writer = try AVAssetWriter(outputURL: outURL, fileType: .mp4)
        let settings: [String: Any] = [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: w,
            AVVideoHeightKey: h,
        ]
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(
            assetWriterInput: input,
            sourcePixelBufferAttributes: [
                kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_32BGRA),
                kCVPixelBufferWidthKey as String: w,
                kCVPixelBufferHeightKey as String: h,
            ]
        )
        writer.add(input)
        guard writer.startWriting() else {
            throw HelperError.failed("AVAssetWriter 启动失败: \(writer.error?.localizedDescription ?? "")")
        }
        writer.startSession(atSourceTime: .zero)

        let fps: Int32 = 10
        let framesPerImg = max(2, Int(round(secPerImg * Double(fps))))
        var frameIdx = 0
        for img in images {
            guard let pb = makePixelBuffer(from: img, width: w, height: h) else { continue }
            for _ in 0..<framesPerImg {
                while !input.isReadyForMoreMediaData {
                    try await Task.sleep(nanoseconds: 10_000_000)
                }
                let pt = CMTime(value: CMTimeValue(frameIdx), timescale: fps)
                adaptor.append(pb, withPresentationTime: pt)
                frameIdx += 1
            }
        }
        input.markAsFinished()
        await writer.finishWriting()
        if writer.status != .completed {
            throw HelperError.failed("写入失败: \(writer.error?.localizedDescription ?? "")")
        }
        try printJSON(["video": outPath, "duration": Double(frameIdx) / Double(fps), "frames": frameIdx])
    }

    static func makePixelBuffer(from img: CGImage, width: Int, height: Int) -> CVPixelBuffer? {
        return makeFittedPixelBuffer(from: img, width: width, height: height, stretch: true)
    }

    static func makeFittedPixelBuffer(from img: CGImage, width: Int, height: Int, stretch: Bool = false) -> CVPixelBuffer? {
        var pb: CVPixelBuffer?
        let attrs: [CFString: Any] = [
            kCVPixelBufferCGImageCompatibilityKey: true,
            kCVPixelBufferCGBitmapContextCompatibilityKey: true,
        ]
        guard CVPixelBufferCreate(kCFAllocatorDefault, width, height, kCVPixelFormatType_32BGRA, attrs as CFDictionary, &pb) == kCVReturnSuccess,
              let buffer = pb else { return nil }
        CVPixelBufferLockBaseAddress(buffer, [])
        defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
        guard let ctx = CGContext(
            data: CVPixelBufferGetBaseAddress(buffer),
            width: width,
            height: height,
            bitsPerComponent: 8,
            bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        ) else { return nil }
        ctx.interpolationQuality = .high
        ctx.setFillColor(red: 0.067, green: 0.075, blue: 0.102, alpha: 1.0)
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        if stretch || img.width <= 0 || img.height <= 0 {
            ctx.draw(img, in: CGRect(x: 0, y: 0, width: width, height: height))
        } else {
            let scale = min(Double(width) / Double(img.width), Double(height) / Double(img.height))
            let dw = Double(img.width) * scale
            let dh = Double(img.height) * scale
            let dx = (Double(width) - dw) * 0.5
            let dy = (Double(height) - dh) * 0.5
            ctx.draw(img, in: CGRect(x: dx, y: dy, width: dw, height: dh))
        }
        return buffer
    }

    // MARK: - 4. 查找指定 Mac / iOS兼容应用的主窗口 ID
    static func findMacWindowInfo(bundleId: String) -> (info: [String: Any]?, reason: String) {
        let target = bundleId.lowercased()
        let pids = Set(
            NSWorkspace.shared.runningApplications
                .filter { ($0.bundleIdentifier ?? "").lowercased() == target }
                .map { $0.processIdentifier }
        )
        if pids.isEmpty {
            return (nil, "应用未运行")
        }
        let opts: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
        guard let list = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] else {
            return (nil, "无法枚举窗口")
        }
        var best: [String: Any]?
        var bestArea: Double = 0
        for w in list {
            guard let pid = w[kCGWindowOwnerPID as String] as? pid_t, pids.contains(pid),
                  let layer = w[kCGWindowLayer as String] as? Int, layer == 0,
                  let wid = w[kCGWindowNumber as String] as? Int,
                  let bounds = w[kCGWindowBounds as String] as? [String: Any] else { continue }
            let bw = (bounds["Width"] as? Double) ?? Double(bounds["Width"] as? Int ?? 0)
            let bh = (bounds["Height"] as? Double) ?? Double(bounds["Height"] as? Int ?? 0)
            if bw < 100 || bh < 100 { continue }
            let area = bw * bh
            if area > bestArea {
                bestArea = area
                let bx = (bounds["X"] as? Double) ?? Double(bounds["X"] as? Int ?? 0)
                let by = (bounds["Y"] as? Double) ?? Double(bounds["Y"] as? Int ?? 0)
                best = [
                    "found": true,
                    "pid": Int(pid),
                    "windowId": wid,
                    "title": (w[kCGWindowName as String] as? String) ?? "",
                    "owner": (w[kCGWindowOwnerName as String] as? String) ?? "",
                    "bounds": ["x": bx, "y": by, "w": bw, "h": bh],
                ]
            }
        }
        return (best, "未找到可见主窗口（可能已最小化或未开窗口）")
    }

    static func runMacWindow(bundleId: String) throws {
        let (best, reason) = findMacWindowInfo(bundleId: bundleId)
        try printJSON(best ?? ["found": false, "reason": reason])
    }

    // MARK: - 5. 通过 AppKit 安全退出运行中的应用（不唤醒未启动实例、不触发 AppleScript）
    static func runMacTerminate(bundleId: String, force: Bool) async throws {
        let target = bundleId.lowercased()
        let apps = NSWorkspace.shared.runningApplications.filter {
            ($0.bundleIdentifier ?? "").lowercased() == target
        }
        if apps.isEmpty {
            try printJSON(["terminated": 0, "remaining": 0])
            return
        }
        for app in apps {
            _ = app.terminate()
        }
        let softDeadline = Date().addingTimeInterval(1.5)
        while Date() < softDeadline {
            if apps.allSatisfy({ $0.isTerminated }) {
                break
            }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        var remaining = apps.filter { !$0.isTerminated }
        if force && !remaining.isEmpty {
            for app in remaining {
                _ = app.forceTerminate()
            }
            let forceDeadline = Date().addingTimeInterval(0.8)
            while Date() < forceDeadline {
                if remaining.allSatisfy({ $0.isTerminated }) {
                    break
                }
                try await Task.sleep(nanoseconds: 100_000_000)
            }
            remaining = apps.filter { !$0.isTerminated }
        }
        try printJSON([
            "terminated": max(0, apps.count - remaining.count),
            "remaining": remaining.count,
        ])
    }

    // MARK: - 6. 检测体验官操作状态（零辅助功能/事件监听权限）
    static func runMacInputState(bundleId: String) throws {
        let leftDown = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .leftMouseDown)
        let leftUp = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .leftMouseUp)
        let rightDown = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .rightMouseDown)
        let keyDown = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown)
        let scrollSec = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .scrollWheel)
        let clickSec = min(leftDown, leftUp)

        let candidates: [(String, Double)] = [
            ("click", clickSec),
            ("right_click", rightDown),
            ("key", keyDown),
            ("scroll", scrollSec),
        ]
        var bestType = "click"
        var bestSec = clickSec
        for (tp, sec) in candidates where sec.isFinite && sec < bestSec {
            bestType = tp
            bestSec = sec
        }

        let frontBidRaw = NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? ""
        let frontBid = frontBidRaw.lowercased()
        let allowedSystem: Set<String> = [
            "com.apple.coreservicesuiagent",
            "com.apple.securityagent",
            "com.apple.storekituiservice",
            "com.apple.appstore",
            "com.apple.usernotificationcenter",
            "com.apple.authenticationservicesui",
            "com.apple.commerce",
        ]
        let targetActive = (frontBid == bundleId.lowercased()) || allowedSystem.contains(frontBid)

        let pt = CGEvent(source: nil)?.location ?? .zero
        var inWindow = false
        var relX: Double? = nil
        var relY: Double? = nil
        let (winInfo, _) = findMacWindowInfo(bundleId: bundleId)
        if let bounds = winInfo?["bounds"] as? [String: Any] {
            let bx = (bounds["x"] as? Double) ?? 0
            let by = (bounds["y"] as? Double) ?? 0
            let bw = (bounds["w"] as? Double) ?? 0
            let bh = (bounds["h"] as? Double) ?? 0
            if bw > 0 && bh > 0 && pt.x >= bx && pt.x <= bx + bw && pt.y >= by && pt.y <= by + bh {
                inWindow = true
                relX = ((pt.x - bx) / bw * 1000.0).rounded() / 1000.0
                relY = ((pt.y - by) / bh * 1000.0).rounded() / 1000.0
            }
        }

        var out: [String: Any] = [
            "frontmost": frontBidRaw,
            "targetActive": targetActive,
            "lastActionSec": bestSec.isFinite ? (bestSec * 1000.0).rounded() / 1000.0 : 99999.0,
            "lastActionType": bestType,
            "clickSec": clickSec.isFinite ? (clickSec * 1000.0).rounded() / 1000.0 : 99999.0,
            "keySec": keyDown.isFinite ? (keyDown * 1000.0).rounded() / 1000.0 : 99999.0,
            "scrollSec": scrollSec.isFinite ? (scrollSec * 1000.0).rounded() / 1000.0 : 99999.0,
            "inWindow": inWindow,
        ]
        if let rx = relX, let ry = relY {
            out["relX"] = rx
            out["relY"] = ry
        }
        try printJSON(out)
    }

    // MARK: - 7. 按时间戳清单合成等比同步 MP4 视频
    static func runAssembleVideo(manifestPath: String, outPath: String) async throws {
        let mData = try Data(contentsOf: URL(fileURLWithPath: manifestPath))
        guard let manifest = try JSONSerialization.jsonObject(with: mData) as? [String: Any],
              let items = manifest["frames"] as? [[String: Any]], !items.isEmpty else {
            throw HelperError.failed("视频合成清单为空")
        }
        let endTime = (manifest["endTime"] as? Double) ?? Double(manifest["endTime"] as? Int ?? 0)
        let maxW = (manifest["maxWidth"] as? Double) ?? 720.0
        let maxH = (manifest["maxHeight"] as? Double) ?? 1440.0

        var entries: [(path: String, t: Double)] = []
        var sizeCounts: [String: (w: Int, h: Int, count: Int)] = [:]
        for item in items {
            guard let p = item["path"] as? String else { continue }
            let tVal = (item["t"] as? Double) ?? Double(item["t"] as? Int ?? 0)
            guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: p) as CFURL, nil) else { continue }
            var pw = 0
            var ph = 0
            if let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any] {
                pw = (props[kCGImagePropertyPixelWidth] as? Int) ?? 0
                ph = (props[kCGImagePropertyPixelHeight] as? Int) ?? 0
            }
            if pw > 0 && ph > 0 {
                let key = "\(pw)x\(ph)"
                let prev = sizeCounts[key]?.count ?? 0
                sizeCounts[key] = (pw, ph, prev + 1)
            }
            entries.append((p, max(0.0, tVal)))
        }
        guard !entries.isEmpty else {
            throw HelperError.failed("没有可用于合成视频的有效图片帧")
        }

        let modeSize = sizeCounts.values.max(by: { $0.count < $1.count })
        let baseW = Double(modeSize?.w ?? 576)
        let baseH = Double(modeSize?.h ?? 1090)
        let scale = min(1.0, min(maxW / max(1.0, baseW), maxH / max(1.0, baseH)))
        let outW = max(2, (Int(round(baseW * scale)) / 2) * 2)
        let outH = max(2, (Int(round(baseH * scale)) / 2) * 2)

        let outURL = URL(fileURLWithPath: outPath)
        try FileManager.default.createDirectory(at: outURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? FileManager.default.removeItem(at: outURL)

        let writer = try AVAssetWriter(outputURL: outURL, fileType: .mp4)
        let settings: [String: Any] = [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: outW,
            AVVideoHeightKey: outH,
        ]
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(
            assetWriterInput: input,
            sourcePixelBufferAttributes: [
                kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_32BGRA),
                kCVPixelBufferWidthKey as String: outW,
                kCVPixelBufferHeightKey as String: outH,
            ]
        )
        writer.add(input)
        guard writer.startWriting() else {
            throw HelperError.failed("AVAssetWriter 启动失败: \(writer.error?.localizedDescription ?? "")")
        }
        writer.startSession(atSourceTime: .zero)

        let timescale: CMTimeScale = 600
        var written = 0
        var prevTs = -1.0
        var lastImg: CGImage?

        func appendFrame(_ cgImg: CGImage, at sec: Double) async {
            while !input.isReadyForMoreMediaData {
                try? await Task.sleep(nanoseconds: 5_000_000)
            }
            if let pb = makeFittedPixelBuffer(from: cgImg, width: outW, height: outH, stretch: false) {
                let cm = CMTime(seconds: sec, preferredTimescale: timescale)
                adaptor.append(pb, withPresentationTime: cm)
                written += 1
                prevTs = sec
            }
        }

        for entry in entries {
            guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: entry.path) as CFURL, nil),
                  let cgImg = CGImageSourceCreateImageAtIndex(src, 0, nil) else { continue }
            if written == 0 && entry.t > 0.05 {
                await appendFrame(cgImg, at: 0.0)
            }
            let ts = prevTs < 0 ? 0.0 : max(prevTs + 0.04, entry.t)
            await appendFrame(cgImg, at: ts)
            lastImg = cgImg
        }

        if let tailImg = lastImg {
            let tailTs = max(prevTs + 0.4, endTime)
            if tailTs > prevTs + 0.05 || written <= 1 {
                await appendFrame(tailImg, at: max(prevTs + 0.05, tailTs))
            }
        }

        input.markAsFinished()
        await writer.finishWriting()
        if writer.status != .completed {
            throw HelperError.failed("合成视频写入失败: \(writer.error?.localizedDescription ?? "")")
        }
        try printJSON([
            "video": outPath,
            "duration": round(max(0.0, prevTs) * 100.0) / 100.0,
            "frames": written,
            "width": outW,
            "height": outH,
        ])
    }

    // MARK: - 8. macOS Accessibility 控件树感知与安全点击 / 按键
    static func axString(_ el: AXUIElement, _ attr: CFString) -> String {
        var obj: CFTypeRef?
        guard AXUIElementCopyAttributeValue(el, attr, &obj) == .success else { return "" }
        if let s = obj as? String { return s.trimmingCharacters(in: .whitespacesAndNewlines) }
        return ""
    }

    static func axFrame(_ el: AXUIElement) -> CGRect {
        var posObj: CFTypeRef?
        var sizeObj: CFTypeRef?
        var pt = CGPoint.zero
        var sz = CGSize.zero
        if AXUIElementCopyAttributeValue(el, kAXPositionAttribute as CFString, &posObj) == .success,
           let p = posObj {
            AXValueGetValue(p as! AXValue, .cgPoint, &pt)
        }
        if AXUIElementCopyAttributeValue(el, kAXSizeAttribute as CFString, &sizeObj) == .success,
           let s = sizeObj {
            AXValueGetValue(s as! AXValue, .cgSize, &sz)
        }
        return CGRect(origin: pt, size: sz)
    }

    static func axEnabled(_ el: AXUIElement) -> Bool {
        var obj: CFTypeRef?
        if AXUIElementCopyAttributeValue(el, kAXEnabledAttribute as CFString, &obj) == .success,
           let b = obj as? Bool {
            return b
        }
        return true
    }

    static func runMacUITree(bundleId: String) throws {
        let (winInfo, reason) = findMacWindowInfo(bundleId: bundleId)
        var elements: [[String: Any]] = []
        let interactiveRoles: Set<String> = [
            "AXButton", "AXLink", "AXRadioButton", "AXCheckBox",
            "AXTab", "AXPopUpButton", "AXSwitch", "AXCell", "AXStaticText",
        ]

        if AXIsProcessTrusted(),
           let pid = winInfo?["pid"] as? Int,
           let bounds = winInfo?["bounds"] as? [String: Any] {
            let bx = (bounds["x"] as? Double) ?? 0
            let by = (bounds["y"] as? Double) ?? 0
            let bw = (bounds["w"] as? Double) ?? 0
            let bh = (bounds["h"] as? Double) ?? 0
            if bw > 0 && bh > 0 {
                let axApp = AXUIElementCreateApplication(pid_t(pid))
                var winsObj: CFTypeRef?
                if AXUIElementCopyAttributeValue(axApp, kAXWindowsAttribute as CFString, &winsObj) == .success,
                   let wins = winsObj as? [AXUIElement] {
                    var visited = 0
                    func walk(_ el: AXUIElement, depth: Int) {
                        if depth > 12 || visited >= 100 || elements.count >= 80 { return }
                        visited += 1
                        let role = axString(el, kAXRoleAttribute as CFString)
                        let title = axString(el, kAXTitleAttribute as CFString)
                        let desc = axString(el, kAXDescriptionAttribute as CFString)
                        let val = axString(el, kAXValueAttribute as CFString)
                        let txt = [title, desc, val].first(where: { !$0.isEmpty }) ?? ""
                        let rc = axFrame(el)
                        let cx = rc.midX
                        let cy = rc.midY
                        if depth > 0 && rc.width >= 12 && rc.height >= 12
                            && (cy - by) >= 30 && cx >= bx && cx <= bx + bw && cy >= by && cy <= by + bh {
                            let isCandidate = interactiveRoles.contains(role)
                                || (!txt.isEmpty && rc.width > 20 && rc.height > 18 && rc.width <= bw * 0.96 && rc.height <= bh * 0.75)
                            if isCandidate {
                                elements.append([
                                    "role": role,
                                    "label": String(txt.prefix(80)),
                                    "enabled": axEnabled(el),
                                    "x": (((cx - bx) / bw) * 1000.0).rounded() / 1000.0,
                                    "y": (((cy - by) / bh) * 1000.0).rounded() / 1000.0,
                                    "w": ((rc.width / bw) * 1000.0).rounded() / 1000.0,
                                    "h": ((rc.height / bh) * 1000.0).rounded() / 1000.0,
                                ])
                            }
                        }
                        var childrenObj: CFTypeRef?
                        if AXUIElementCopyAttributeValue(el, kAXChildrenAttribute as CFString, &childrenObj) == .success,
                           let children = childrenObj as? [AXUIElement] {
                            for ch in children { walk(ch, depth: depth + 1) }
                        }
                    }
                    for w in wins { walk(w, depth: 0) }
                }
            }
        }

        // 检测前台系统弹窗（如权限请求或 StoreKit 内购框），提取安全可点按钮坐标
        var systemDialog: [String: Any]? = nil
        let allowedSystem: Set<String> = [
            "com.apple.coreservicesuiagent",
            "com.apple.storekituiservice",
            "com.apple.securityagent",
            "com.apple.usernotificationcenter",
            "com.apple.appstore",
            "com.apple.commerce",
            "com.apple.amsuipaymentviewservice",
            "com.apple.passkit.paymentauthorizationuiextension",
        ]
        if AXIsProcessTrusted(),
           let front = NSWorkspace.shared.frontmostApplication,
           let frontBid = front.bundleIdentifier?.lowercased(),
           allowedSystem.contains(frontBid) {
            let sysAx = AXUIElementCreateApplication(front.processIdentifier)
            var sysWinsObj: CFTypeRef?
            var sysBtns: [[String: Any]] = []
            if AXUIElementCopyAttributeValue(sysAx, kAXWindowsAttribute as CFString, &sysWinsObj) == .success,
               let sysWins = sysWinsObj as? [AXUIElement] {
                var visited = 0
                func walkSys(_ el: AXUIElement, depth: Int) {
                    if depth > 10 || visited >= 60 { return }
                    visited += 1
                    let role = axString(el, kAXRoleAttribute as CFString)
                    let txt = [
                        axString(el, kAXTitleAttribute as CFString),
                        axString(el, kAXDescriptionAttribute as CFString),
                    ].first(where: { !$0.isEmpty }) ?? ""
                    let rc = axFrame(el)
                    if role == "AXButton" && !txt.isEmpty && rc.width >= 20 && rc.height >= 16 {
                        sysBtns.append([
                            "label": String(txt.prefix(80)),
                            "absX": (rc.midX * 10.0).rounded() / 10.0,
                            "absY": (rc.midY * 10.0).rounded() / 10.0,
                        ])
                    }
                    var childrenObj: CFTypeRef?
                    if AXUIElementCopyAttributeValue(el, kAXChildrenAttribute as CFString, &childrenObj) == .success,
                       let children = childrenObj as? [AXUIElement] {
                        for ch in children { walkSys(ch, depth: depth + 1) }
                    }
                }
                for sw in sysWins { walkSys(sw, depth: 0) }
            }
            if !sysBtns.isEmpty {
                systemDialog = [
                    "bundleId": front.bundleIdentifier ?? "",
                    "buttons": sysBtns,
                ]
            }
        }

        var out: [String: Any] = [
            "found": (!elements.isEmpty || systemDialog != nil),
            "axGranted": AXIsProcessTrusted(),
            "elements": elements,
        ]
        if let bounds = winInfo?["bounds"] { out["bounds"] = bounds }
        if winInfo == nil { out["reason"] = reason }
        if let sd = systemDialog { out["systemDialog"] = sd }
        try printJSON(out)
    }

    /// 规范化 Mac / iOS 兼容窗口至 iPhone 竖屏比例（若系统允许缩放）；若 Apple 锁定窗口尺寸则安全返回 locked=true。
    static func runMacResizeWindow(bundleId: String, targetW: Double, targetH: Double) throws {
        guard AXIsProcessTrusted() else {
            try printJSON(["ok": false, "resized": false, "locked": false, "reason": "未开启辅助功能权限"])
            return
        }
        let (winInfo, reason) = findMacWindowInfo(bundleId: bundleId)
        guard let pid = winInfo?["pid"] as? Int,
              let bounds = winInfo?["bounds"] as? [String: Any] else {
            try printJSON(["ok": false, "resized": false, "locked": false, "reason": reason])
            return
        }
        let curW = (bounds["w"] as? Double) ?? 0
        let curH = (bounds["h"] as? Double) ?? 0
        let axApp = AXUIElementCreateApplication(pid_t(pid))
        var winsObj: CFTypeRef?
        guard AXUIElementCopyAttributeValue(axApp, kAXWindowsAttribute as CFString, &winsObj) == .success,
              let wins = winsObj as? [AXUIElement], let win = wins.first else {
            try printJSON(["ok": false, "resized": false, "locked": false, "w": curW, "h": curH, "reason": "无法获取 AX 窗口对象"])
            return
        }
        var settable: DarwinBoolean = false
        let canSetSize = (AXUIElementIsAttributeSettable(win, kAXSizeAttribute as CFString, &settable) == .success) && settable.boolValue
        if !canSetSize {
            try printJSON([
                "ok": true,
                "resized": false,
                "locked": true,
                "w": round(curW),
                "h": round(curH),
                "reason": "Apple iOS 兼容窗口已锁定尺寸，无法通过系统 API 调整比例",
            ])
            return
        }
        // 按主屏幕可用高度自适应缩放，严格保持目标竖屏宽高比（默认 393x852）
        let maxAvailH = Double(NSScreen.main?.visibleFrame.height ?? 900.0) - 48.0
        let ratio = max(0.35, min(0.65, targetW / max(1.0, targetH)))
        let finalH = max(560.0, min(targetH, maxAvailH))
        let finalW = (finalH * ratio).rounded()
        var newSize = CGSize(width: finalW, height: finalH.rounded())
        if let axVal = AXValueCreate(.cgSize, &newSize) {
            _ = AXUIElementSetAttributeValue(win, kAXSizeAttribute as CFString, axVal)
        }
        let afterRc = axFrame(win)
        let changed = abs(afterRc.width - curW) > 6 || abs(afterRc.height - curH) > 6
        try printJSON([
            "ok": true,
            "resized": changed,
            "locked": !changed,
            "w": round(afterRc.width > 0 ? afterRc.width : curW),
            "h": round(afterRc.height > 0 ? afterRc.height : curH),
        ])
    }

    /// 零干扰后台 AXPress：不移动用户鼠标、不抢夺前台窗口焦点，直接通过 Accessibility 触发目标控件点击。
    static func tryBackgroundAXPress(pid: pid_t, absX: Double, absY: Double) -> Bool {
        let axApp = AXUIElementCreateApplication(pid)
        var hit: AXUIElement?
        guard AXUIElementCopyElementAtPosition(axApp, Float(absX), Float(absY), &hit) == .success,
              var cur = hit else {
            return false
        }
        for _ in 0..<4 {
            var actionsObj: CFArray?
            if AXUIElementCopyActionNames(cur, &actionsObj) == .success,
               let actions = actionsObj as? [String],
               actions.contains(kAXPressAction as String) {
                let role = axString(cur, kAXRoleAttribute as CFString)
                if role != "AXWindow" && role != "AXApplication" {
                    if AXUIElementPerformAction(cur, kAXPressAction as CFString) == .success {
                        return true
                    }
                }
            }
            var parentObj: CFTypeRef?
            guard AXUIElementCopyAttributeValue(cur, kAXParentAttribute as CFString, &parentObj) == .success,
                  let parent = parentObj else {
                break
            }
            cur = (parent as! AXUIElement)
        }
        return false
    }

    static func sendMouseClick(at pt: CGPoint) async {
        let src = CGEventSource(stateID: .hidSystemState)
        if let move = CGEvent(mouseEventSource: src, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left) {
            move.post(tap: .cghidEventTap)
        }
        try? await Task.sleep(nanoseconds: 20_000_000)
        if let down = CGEvent(mouseEventSource: src, mouseType: .leftMouseDown, mouseCursorPosition: pt, mouseButton: .left) {
            down.post(tap: .cghidEventTap)
        }
        try? await Task.sleep(nanoseconds: 45_000_000)
        if let up = CGEvent(mouseEventSource: src, mouseType: .leftMouseUp, mouseCursorPosition: pt, mouseButton: .left) {
            up.post(tap: .cghidEventTap)
        }
    }

    static func runMacClick(bundleId: String, relX: Double, relY: Double) async throws {
        guard AXIsProcessTrusted() else {
            throw HelperError.failed("未开启辅助功能权限：请在 系统设置 -> 隐私与安全性 -> 辅助功能 中勾选当前终端")
        }
        let (winInfo, reason) = findMacWindowInfo(bundleId: bundleId)
        guard let bounds = winInfo?["bounds"] as? [String: Any] else {
            throw HelperError.failed(reason)
        }
        let bx = (bounds["x"] as? Double) ?? 0
        let by = (bounds["y"] as? Double) ?? 0
        let bw = (bounds["w"] as? Double) ?? 0
        let bh = (bounds["h"] as? Double) ?? 0
        guard bw > 20 && bh > 20 else {
            throw HelperError.failed("目标窗口尺寸无效")
        }
        let rx = min(0.97, max(0.03, relX))
        let ry = min(0.97, max(0.06, relY))
        let absX = bx + bw * rx
        let absY = by + bh * ry

        // 策略 1：优先尝试零干扰后台 AXPress（不抢焦点、不动鼠标）
        if let pid = winInfo?["pid"] as? Int,
           tryBackgroundAXPress(pid: pid_t(pid), absX: absX, absY: absY) {
            try printJSON([
                "ok": true,
                "method": "ax_press",
                "background": true,
                "relX": (rx * 1000.0).rounded() / 1000.0,
                "relY": (ry * 1000.0).rounded() / 1000.0,
                "absX": (absX * 10.0).rounded() / 10.0,
                "absY": (absY * 10.0).rounded() / 10.0,
            ])
            return
        }

        // 策略 2：自绘控件兜底——记录原前台应用与鼠标位置，快闪点击后立即无感归还焦点与指针
        let prevApp = NSWorkspace.shared.frontmostApplication
        let prevPt = CGEvent(source: nil)?.location
        let target = bundleId.lowercased()
        let targetApp = NSWorkspace.shared.runningApplications.first(where: { ($0.bundleIdentifier ?? "").lowercased() == target })
        let needSwitch = (prevApp?.processIdentifier != targetApp?.processIdentifier)
        if let app = targetApp, needSwitch {
            _ = app.activate(options: [.activateAllWindows])
            try? await Task.sleep(nanoseconds: 90_000_000)
        }
        await sendMouseClick(at: CGPoint(x: absX, y: absY))
        if let pt = prevPt {
            CGWarpMouseCursorPosition(pt)
        }
        if needSwitch, let pa = prevApp, !pa.isTerminated {
            _ = pa.activate(options: [])
        }
        try printJSON([
            "ok": true,
            "method": "cg_event_restore",
            "background": false,
            "restored": needSwitch,
            "relX": (rx * 1000.0).rounded() / 1000.0,
            "relY": (ry * 1000.0).rounded() / 1000.0,
            "absX": (absX * 10.0).rounded() / 10.0,
            "absY": (absY * 10.0).rounded() / 10.0,
        ])
    }

    static func runMacClickAbs(absX: Double, absY: Double) async throws {
        guard AXIsProcessTrusted() else {
            throw HelperError.failed("未开启辅助功能权限：请在 系统设置 -> 隐私与安全性 -> 辅助功能 中勾选当前终端")
        }
        let prevApp = NSWorkspace.shared.frontmostApplication
        let prevPt = CGEvent(source: nil)?.location
        await sendMouseClick(at: CGPoint(x: absX, y: absY))
        if let pt = prevPt {
            CGWarpMouseCursorPosition(pt)
        }
        if let pa = prevApp, !pa.isTerminated {
            _ = pa.activate(options: [])
        }
        try printJSON([
            "ok": true,
            "restored": true,
            "absX": (absX * 10.0).rounded() / 10.0,
            "absY": (absY * 10.0).rounded() / 10.0,
        ])
    }

    static func runMacPressKey(bundleId: String, keyCode: UInt16) async throws {
        guard AXIsProcessTrusted() else {
            throw HelperError.failed("未开启辅助功能权限")
        }
        let prevApp = NSWorkspace.shared.frontmostApplication
        let target = bundleId.lowercased()
        let targetApp = NSWorkspace.shared.runningApplications.first(where: { ($0.bundleIdentifier ?? "").lowercased() == target })
        let needSwitch = (prevApp?.processIdentifier != targetApp?.processIdentifier)
        if let app = targetApp, needSwitch {
            _ = app.activate(options: [.activateAllWindows])
            try? await Task.sleep(nanoseconds: 80_000_000)
        }
        let src = CGEventSource(stateID: .hidSystemState)
        if let kd = CGEvent(keyboardEventSource: src, virtualKey: CGKeyCode(keyCode), keyDown: true) {
            kd.post(tap: .cghidEventTap)
        }
        try? await Task.sleep(nanoseconds: 40_000_000)
        if let ku = CGEvent(keyboardEventSource: src, virtualKey: CGKeyCode(keyCode), keyDown: false) {
            ku.post(tap: .cghidEventTap)
        }
        if needSwitch, let pa = prevApp, !pa.isTerminated {
            _ = pa.activate(options: [])
        }
        try printJSON(["ok": true, "keycode": Int(keyCode), "restored": needSwitch])
    }
}
