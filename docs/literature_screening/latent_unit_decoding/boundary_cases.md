# Boundary cases (synthetic records, not real papers)

Agreed by the project owner on 2026-12-15 with protocol version 1.0.

### Case 1 (synthetic)
TI: Perturbing capsule dimensions reveals stroke width and skew in handwritten digits
AB: We vary one dimension of the class capsule at a time and decode the result, showing that single dimensions control interpretable properties.
Expected: include (INC). Strand A; single latent units read through a decoder.

### Case 2 (synthetic)
TI: A variational autoencoder of promoter sequences with an interpretable latent space
AB: Traversing individual latent dimensions and decoding the sequences recovers known -10 and -35 elements.
Expected: include (INC). Strand B; latent dimensions decoded into sequence.

### Case 3 (synthetic)
TI: Capsule network for chest X-ray diagnosis with a reconstruction regularizer
AB: Adding the reconstruction loss of Sabour et al. improves accuracy by 1.2%. No further analysis of the decoder is reported.
Expected: exclude E4. Decoder present, explicitly only as a training regularizer.

### Case 4 (synthetic)
TI: Faster dynamic routing for capsule networks on CIFAR-10
AB: A routing variant halves training time and matches accuracy.
Expected: exclude E3. Strand A by population, no decoder or reconstruction at all.

### Case 5 (synthetic)
TI: GAN-designed synthetic promoters validated in Escherichia coli
AB: A WGAN-GP generates 50 bp promoters; 38 of 83 are active in vivo. We report k-mer statistics of the designs.
Expected: exclude E4. Generation and design only, with no reading of the latent. Tests that
distributional statistics of the *output* are not a reading of the *representation*.

### Case 6 (synthetic)
TI: Capsule endoscopy frame classification with a denoising autoencoder
AB: An autoencoder pretrains features for wireless capsule endoscopy images.
Expected: exclude E2. "Capsule" in another sense, and no sequence model; tests that E2 is
reached before E3 and E4.

### Case 7 (synthetic)
TI: Interpretable latent factors of gene expression across tumours
AB: A VAE on bulk RNA-seq expression matrices; latent factors are annotated with pathway enrichment.
Expected: exclude E2. Expression matrices, not a sequence model; tests that "RNA" in the record
does not by itself satisfy strand B.

### Case 8 (synthetic)
TI: Sparse autoencoders on the activations of a trained genomic language model
AB: We train dictionaries on cached activations of a frozen DNA language model and inspect the features they recover.
Expected: include (INC). Strand B; a decoder trained on a frozen model and read unit by unit.
This is the construction the review was built to find.

### Case 9 (synthetic)
TI: What does the capsule encode? A probing study
AB: (no abstract)
Expected: unclear (UNC). No abstract; the title suggests strand A and a probe of the
representation.

### Case 10 (synthetic)
TI: Disentangled representations of enhancer sequences
AB: Our model learns a disentangled latent space of enhancers and achieves state-of-the-art classification.
Expected: unclear (UNC). Strand B and a latent called disentangled, without saying how that was
read; tests that "disentangled" alone does not reach include.

### Case 11 (synthetic)
TI: A survey of generative models for regulatory DNA
AB: We review VAEs, GANs and language models for sequence design, including their latent spaces.
Expected: exclude E1 (review); its reference list is searched separately.

### Case 12 (synthetic)
TI: In-silico mutagenesis maps of a promoter CNN
AB: Mutating each base and rescoring produces attribution maps that recover the -10 box.
Expected: exclude E3. Strand B by population, but the interpretation never passes through a
latent representation; tests the boundary against input-space attribution.
