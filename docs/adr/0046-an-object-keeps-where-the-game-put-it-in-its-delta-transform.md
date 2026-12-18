# An object keeps where the game put it in its delta transform

Users move a Map's objects around in their scenes and want a way back. With the game's placement in an object's own Location, Rotation and Scale, clearing them (Alt+G, Alt+R, Alt+S) sent it to its parent's origin, and the only way back was appending the Map again (issue 2).

So every object the Builder makes holds where the game put it in its delta transform: Delta Location, Delta Rotation (a quaternion) and Delta Scale. Its own Location, Rotation and Scale are left at rest, so clearing them puts it back. This covers every node's object, the child through which a blended renderer draws (ADR 0027), and the lights. A Prop or Structure's root is at the origin, so its delta is at rest too; the objects under it keep theirs.

The hierarchy stays as the bundle has it, so a delta is relative to the parent, not to the Map's origin: moving a parent still moves what is under it, and clearing a child's transform puts it back under its parent as the game placed it.

## Considered Options

- **Own transforms, as before (rejected)**: the placement is lost once changed.
- **Flatten the hierarchy, each delta from the Map's origin (rejected)**: moving a building would leave its doors and windows behind.
- **Keep the placement in a custom property, with an operator to put objects back (rejected)**: Blender already has delta transforms and the clear operators.

## Consequences

- The Object Properties' Transform panel shows zeros; the placement is under Delta Transform.
- Cameras are the user's own and aren't touched, nor are Preview Cameras (ADR 0045).
- The build summary lists any object not at rest, so the build snapshot catches one placed the old way.
