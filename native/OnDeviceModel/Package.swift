// swift-tools-version: 6.2
import PackageDescription

// The library runs on every system the app supports; the model itself needs iOS or macOS 26 (docs/app/e6b-on-device-model.md).
let package = Package(
    name: "OnDeviceModel",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "OnDeviceModel", targets: ["OnDeviceModel"]),
        .executable(name: "device-model", targets: ["ModelCommand"]),
    ],
    targets: [
        .target(name: "OnDeviceModel"),
        .executableTarget(name: "ModelCommand", dependencies: ["OnDeviceModel"]),
        .testTarget(name: "OnDeviceModelTests", dependencies: ["OnDeviceModel"]),
    ]
)
