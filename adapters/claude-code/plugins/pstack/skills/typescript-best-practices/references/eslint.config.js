// Mechanical half of the type rules in ../SKILL.md. Run with typescript-eslint
// (flat config). Mapping table (SKILL.md row -> enforcement):
//
//   Discriminated unions      -> switch-exhaustiveness-check (see Exhaustiveness)
//   Branded types             -> no-restricted-syntax: an identifier property key that
//                                starts with `__` and is anything other than `__brand`
//                                breaks the brand shape; consistent-type-imports keeps
//                                brand types imported as types (see __brand rule below)
//   `unknown` over `any`      -> @typescript-eslint/no-explicit-any
//   No `as` casts             -> @typescript-eslint/no-unnecessary-type-assertion (type-checked)
//                                + consistent-type-assertions (objectLiteralTypeAssertions:
//                                "never") pushes `{...} as T` declarations toward
//                                `satisfies` or an annotation
//   Narrowing hierarchy       -> judgment; `as` is already the last resort and is
//                                covered by the two assertion rules
//   Exhaustiveness            -> @typescript-eslint/switch-exhaustiveness-check; the
//                                `const _exhaustive: never` default arm stays the house
//                                style, the rule catches a switch with neither exhaustive
//                                cases nor a default
//   `satisfies` over `as`     -> consistent-type-assertions with objectLiteralTypeAssertions:
//                                "never" (a prefer-satisfies rule does not exist; this is
//                                the documented mapping)
//   Boundary validation       -> not eslint-expressible; no-explicit-any is the boundary
//                                hint, the parse-at-the-boundary half stays with review
//                                (see SKILL.md)
//   Structured telemetry      -> no-console (deny all), so no `console.log` in shipped code
//
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    files: ["**/*.ts", "**/*.tsx"],
    extends: [tseslint.configs.recommendedTypeChecked],
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      // unknown over any
      "@typescript-eslint/no-explicit-any": "error",

      // No `as` casts
      "@typescript-eslint/no-unnecessary-type-assertion": "error",
      "@typescript-eslint/consistent-type-assertions": [
        "error",
        { assertionStyle: "as", objectLiteralTypeAssertions: "never" },
      ],

      // Exhaustiveness
      "@typescript-eslint/switch-exhaustiveness-check": "error",

      // Branded types: the __brand shape is the only dunder key.
      "no-restricted-syntax": [
        "error",
        {
          selector: "TSPropertySignature[key.name=/^__(?!brand$)/]",
          pattern:
            "Brand with the standard __brand shape: `string & { readonly __brand: \"X\" }`. Validate at the boundary with a type guard, never with `as`.",
        },
      ],
      "@typescript-eslint/consistent-type-imports": [
        "error",
        { fixStyle: "inline-type-imports" },
      ],

      // Structured telemetry
      "no-console": "error",
    },
  },
);
