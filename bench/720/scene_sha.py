from brain.turn.rows import digest
t="One shirtless man is sitting in a room that is illuminated by strong green light."
for s in range(44,52):
    line=f"Scene (vlm, {s} s ago): {t}"
    print(s,len(line),digest(line))
print("want 104 b82720d6a40d5931")
