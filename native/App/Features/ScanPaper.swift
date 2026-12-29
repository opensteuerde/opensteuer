#if os(iOS)
    import UIKit
    import VisionKit

    /// Opens the document camera, which finds the sheet of paper by itself, and reads its words. Answers like `ReadPicture`, with
    /// nothing at all if the person closes the camera. The photos never leave the memory of the app.
    struct ScanPaper: Feature {
        static let name = "scan"

        let screen: Screen

        func handle(_: Data) async throws -> AsyncThrowingStream<Data, Error> {
            guard let photos = try await screen.scan() else { return .one(Data()) }
            guard photos.count <= Pictures.mostPages else { throw Refusal("too_large") }
            return .one(try await TextReader().read(photos))
        }
    }

    /// The camera, as one call that returns when it is closed.
    @MainActor
    final class Camera: NSObject, @preconcurrency VNDocumentCameraViewControllerDelegate {
        private var done: CheckedContinuation<[CGImage]?, Error>?

        func take(over screen: UIViewController) async throws -> [CGImage]? {
            guard VNDocumentCameraViewController.isSupported else { throw Refusal("no_camera") }
            let camera = VNDocumentCameraViewController()
            camera.delegate = self
            return try await withCheckedThrowingContinuation {
                done = $0
                screen.present(camera, animated: true)
            }
        }

        private func close(_ camera: UIViewController, _ result: Result<[CGImage]?, Error>) {
            camera.dismiss(animated: true)
            done?.resume(with: result)
            done = nil
        }

        func documentCameraViewController(_ camera: VNDocumentCameraViewController, didFinishWith scan: VNDocumentCameraScan) {
            // One more than allowed is enough to know that there are too many.
            let pages = (0 ..< min(scan.pageCount, Pictures.mostPages + 1)).compactMap { scan.imageOfPage(at: $0).upright }
            close(camera, .success(pages))
        }

        func documentCameraViewControllerDidCancel(_ camera: VNDocumentCameraViewController) {
            close(camera, .success(nil))
        }

        func documentCameraViewController(_ camera: VNDocumentCameraViewController, didFailWithError _: Error) {
            close(camera, .failure(Refusal("no_camera")))
        }
    }

    private extension UIImage {
        /// The pixels the way the picture is meant to be seen.
        var upright: CGImage? {
            if imageOrientation == .up, let cgImage { return cgImage }
            let format = UIGraphicsImageRendererFormat()
            format.scale = scale
            return UIGraphicsImageRenderer(size: size, format: format).image { _ in draw(at: .zero) }.cgImage
        }
    }
#endif
