extends Node

# Loads the learner's script, instantiates it, lets the first frames run, then quits.
func _ready() -> void:
	var s = load("res://user.gd")
	if s == null:
		get_tree().quit(1)
		return
	var obj = s.new()
	if obj is Node:
		add_child(obj)
	await get_tree().process_frame
	var budget := float(OS.get_environment("GD_MAX_WAIT"))
	if budget <= 0.0:
		budget = 0.05
	var deadline := Time.get_ticks_msec() + int(budget * 1000.0)
	while Time.get_ticks_msec() < deadline:
		await get_tree().process_frame
		if not is_inside_tree():
			return
	get_tree().quit()
