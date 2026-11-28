import torch
a = torch.load("/c/live.pt", map_location="cpu", weights_only=False)
b = torch.load("/c/c_sil0.pt", map_location="cpu", weights_only=False)
p = torch.load("/c/c_sil03.pt", map_location="cpu", weights_only=False)
print("keys", sorted(a), sorted(b))
for k in a:
    x, y = a[k][0], b[k][0]
    if torch.is_tensor(x):
        print(k, tuple(x.shape), x.dtype, "equal" if torch.equal(x, y) else f"maxdiff {(x.float()-y.float()).abs().max().item():.3g}", "dev", x.device)
    else:
        print(k, x, y)
print("pad03 ref_code", tuple(p["ref_code"][0].shape), "head equal to live:", torch.equal(p["ref_code"][0][:120], a["ref_code"][0][:120]))
