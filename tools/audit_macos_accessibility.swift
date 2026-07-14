#!/usr/bin/env swift

import AppKit
import ApplicationServices
import Foundation

let target = CommandLine.arguments.dropFirst().first ?? "ai.debrief.app"
let bundleIdentifier = Int32(target) == nil ? target : "ai.debrief.app"
let nodeLimit = Int(CommandLine.arguments.dropFirst(2).first ?? "2500") ?? 2500

let processIdentifier: pid_t
if let rawPID = Int32(target) {
    processIdentifier = pid_t(rawPID)
} else if let application = NSRunningApplication.runningApplications(
    withBundleIdentifier: bundleIdentifier
).first ?? NSWorkspace.shared.runningApplications.first(where: {
    $0.localizedName?.localizedCaseInsensitiveCompare("debrief") == .orderedSame
}) {
    processIdentifier = application.processIdentifier
} else {
    fputs("No running application found for target \(target)\n", stderr)
    exit(2)
}

let root = AXUIElementCreateApplication(processIdentifier)
var visited = Set<CFHashCode>()
var emitted = 0

guard AXIsProcessTrusted() else {
    fputs(
        "Accessibility access is unavailable for this process; no system permission prompt was requested.\n",
        stderr
    )
    exit(3)
}

func attribute(_ element: AXUIElement, _ name: String) -> AnyObject? {
    var value: CFTypeRef?
    let error = AXUIElementCopyAttributeValue(element, name as CFString, &value)
    return error == .success ? value : nil
}

func text(_ element: AXUIElement, _ name: String) -> String {
    attribute(element, name) as? String ?? ""
}

func children(_ element: AXUIElement) -> [AXUIElement] {
    attribute(element, kAXChildrenAttribute) as? [AXUIElement] ?? []
}

func clean(_ value: String) -> String {
    value.replacingOccurrences(of: "\n", with: " ")
        .replacingOccurrences(of: "\t", with: " ")
        .trimmingCharacters(in: .whitespacesAndNewlines)
}

func walk(_ element: AXUIElement, depth: Int) {
    guard emitted < nodeLimit else { return }
    let identity = CFHash(element)
    guard visited.insert(identity).inserted else { return }

    let role = text(element, kAXRoleAttribute)
    let subrole = text(element, kAXSubroleAttribute)
    let title = text(element, kAXTitleAttribute)
    let description = text(element, kAXDescriptionAttribute)
    let value = text(element, kAXValueAttribute)
    let identifier = text(element, kAXIdentifierAttribute)
    let childNodes = children(element)

    let fields = [
        role.isEmpty ? "AXUnknown" : role,
        subrole,
        title,
        description,
        value,
        identifier,
    ].map(clean).filter { !$0.isEmpty }
    print(String(repeating: "  ", count: depth) + fields.joined(separator: " | "))
    emitted += 1

    for child in childNodes {
        walk(child, depth: depth + 1)
    }
}

walk(root, depth: 0)
if emitted >= nodeLimit {
    fputs("Node limit reached: \(nodeLimit)\n", stderr)
}
