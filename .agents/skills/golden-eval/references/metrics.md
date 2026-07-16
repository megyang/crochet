# Golden metrics

- **Classification accuracy:** predicted category is an accepted category.
- **Stitch top-1/top-3:** an accepted canonical stitch ID appears first/anywhere in the ranked candidates.
- **Abstention accuracy:** the system abstains exactly when the fixture expects abstention.
- **Unsupported-inference rate:** unsupported cases that receive authoritative stitch or row counts; target zero.
- **Valid-math rate:** calculated patterns passing every deterministic invariant; target one.

Always inspect per-case failures. Aggregate scores are diagnostic signals, not proof that photographic reconstruction is correct.
