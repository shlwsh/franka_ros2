cmake_minimum_required(VERSION 3.8)
project(franka_v1_sim_bringup)
find_package(ament_cmake REQUIRED)

set(sim "${CMAKE_CURRENT_SOURCE_DIR}/../sim")
install(FILES "${sim}/controllers.yaml" "${sim}/verify_motion.py" "${sim}/launch.py"
  DESTINATION share/${PROJECT_NAME}/pilot)
install(DIRECTORY launch config DESTINATION share/${PROJECT_NAME})
install(PROGRAMS scripts/verify_stations scripts/start_clinic_sim scripts/demo_motion scripts/interactive_drag DESTINATION lib/${PROJECT_NAME})
ament_package()
