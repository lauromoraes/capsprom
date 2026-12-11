# Boundary cases (synthetic records, not real papers)

Agreed by the project owner on 2026-12-11 with protocol version 1.0.

### Case 1 (synthetic)
TI: Explaining capsule network decisions through routing coefficients in chest X-ray diagnosis
AB: We visualize coupling coefficients between primary and class capsules as heatmaps and show they highlight lesions.
Expected: include (INC). Capsule network; explanation from routing coefficients.

### Case 2 (synthetic)
TI: An interpretable capsule network for enhancer identification
AB: A CNN with a capsule layer predicts enhancers with AUROC 0.93; the model is interpretable.
Expected: unclear (UNC). Capsule network; "interpretable" without naming the quantity.

### Case 3 (synthetic)
TI: Capsule endoscopy image classification with explainable deep learning
AB: Grad-CAM explanations for a ResNet classifying wireless capsule endoscopy frames.
Expected: exclude E2. "Capsule" in another sense; tests that E2 is reached before E3.

### Case 4 (synthetic)
TI: Faster dynamic routing for capsule networks on CIFAR-10
AB: A routing variant halves training time and matches accuracy.
Expected: exclude E3. Capsule network, performance only.

### Case 5 (synthetic)
TI: A survey of explainability in capsule networks
AB: We review methods that interpret routing and capsule activations.
Expected: exclude E1 (review); its reference list is searched separately.

### Case 6 (synthetic, title only)
TI: What do capsules see? Probing routing in capsule networks
AB: (none)
Expected: unclear (UNC). No abstract; title suggests capsules and analysis of routing.
