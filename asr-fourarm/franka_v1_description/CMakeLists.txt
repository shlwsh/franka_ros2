cmake_minimum_required(VERSION 3.8)
project(franka_v1_description)
find_package(ament_cmake REQUIRED)

# The offline pilot and installed model share the same geometry and generator.
set(sim "${CMAKE_CURRENT_SOURCE_DIR}/../sim")
install(FILES "${sim}/model.py" "${sim}/links.csv" DESTINATION share/${PROJECT_NAME})
foreach(link base yaw upper fore wrist)
  install(FILES "${sim}/${link}.stl" DESTINATION share/${PROJECT_NAME}/meshes)
endforeach()
ament_package()
