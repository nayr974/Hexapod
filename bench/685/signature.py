import sys, onnxruntime as ort
print("onnxruntime", ort.__version__)
for p in sys.argv[1:]:
    o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.inter_op_num_threads = 1
    s = ort.InferenceSession(p, sess_options=o, providers=["CPUExecutionProvider"])
    m = s.get_modelmeta()
    print("==", p.rsplit("/", 1)[-1], "producer", m.producer_name, "graph", m.graph_name, "opset?", m.version)
    for i in s.get_inputs(): print("  in ", i.name, i.shape, i.type)
    for i in s.get_outputs(): print("  out", i.name, i.shape, i.type)
