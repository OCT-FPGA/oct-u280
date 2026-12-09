"""Two OCT U280 hosts with two storage VLANs and one shared router transit VLAN."""

import geni.portal as portal
import geni.rspec.pg as pg
import geni.rspec.emulab

pc = portal.Context()
request = pc.makeRequestRSpec()

imageList = [
    ("urn:publicid:IDN+emulab.net+image+emulab-ops//UBUNTU22-64-STD", "Ubuntu 22.04"),
    ("urn:publicid:IDN+emulab.net+image+emulab-ops//UBUNTU20-64-STD", "Ubuntu 20.04"),
]
workflow = ["Vitis", "Vivado"]
toolVersion = ["2023.2", "2023.1"]

pc.defineParameter(
    "nodes", "Two OCT hosts (A,B)", portal.ParameterType.STRING, "pc160,pc161",
    longDescription="Enter two UMass OCT host names separated by a comma. "
    "The first host uses link1 for storage and the second uses link2.",
)
pc.defineParameter(
    "testVlanCount", "Number of extra host test VLANs", portal.ParameterType.INTEGER, 0,
    longDescription="Each extra VLAN connects eth3 on both hosts. "
    "Use 0 for the three baseline VLANs. Tags are assigned at launch.",
)
pc.defineParameter(
    "connectFpgaPorts", "Connect FPGA ports to the same VLANs",
    portal.ParameterType.BOOLEAN, False,
    longDescription="Select at launch to connect each FPGA's eth0 to its local "
    "storage VLAN and its eth1 to the shared transit VLAN.",
)
pc.defineParameter(
    "workflow", "Workflow", portal.ParameterType.STRING, workflow[0], workflow,
    longDescription="Select Vitis for application acceleration or Vivado for the traditional workflow.",
)
pc.defineParameter(
    "toolVersion", "Tool Version", portal.ParameterType.STRING, toolVersion[0], toolVersion,
)
pc.defineParameter(
    "osImage", "Select Image", portal.ParameterType.IMAGE, imageList[0], imageList,
)
pc.defineParameter(
    "remoteDesktop", "Remote Desktop Access", portal.ParameterType.BOOLEAN, False,
    longDescription="Install GNOME desktop and VNC server.",
)
pc.defineParameter(
    "tempFileSystemSize", "Temporary Filesystem Size", portal.ParameterType.INTEGER, 0,
    advanced=True, longDescription="Temporary disk space per host in GB.",
)
pc.defineParameter(
    "tempFileSystemMax", "Temp Filesystem Max Space", portal.ParameterType.BOOLEAN, False,
    advanced=True, longDescription="Allocate all available temporary disk space.",
)
pc.defineParameter(
    "tempFileSystemMount", "Temporary Filesystem Mount Point",
    portal.ParameterType.STRING, "/mydata", advanced=True,
)

params = pc.bindParameters()
nodeList = [node.strip() for node in params.nodes.split(",")]

if len(nodeList) != 2 or "" in nodeList or len(set(nodeList)) != 2:
    pc.reportError(portal.ParameterError(
        "Enter exactly two distinct UMass host names separated by a comma.", ["nodes"]
    ))

if params.testVlanCount < 0:
    pc.reportError(portal.ParameterError(
        "The test VLAN count must be zero or more.", ["testVlanCount"]
    ))

pc.verifyParameters()

lanA = request.Link("link1", "vlan")
lanB = request.Link("link2", "vlan")
lanTransit = request.Link("link3", "vlan")

testLinks = [
    request.Link("test-vlan-{:02d}".format(i), "vlan")
    for i in range(1, params.testVlanCount + 1)
]

for link in [lanA, lanB, lanTransit] + testLinks:
    link.link_multiplexing = True
    link.best_effort = True

umass = "urn:publicid:IDN+cloudlab.umass.edu+authority+cm"

for nodeName, local_link in zip(nodeList, [lanA, lanB]):
    host = request.RawPC(nodeName)
    host.component_manager_id = umass
    host.component_id = nodeName
    host.disk_image = params.osImage

    if params.tempFileSystemSize > 0 or params.tempFileSystemMax:
        bs = host.Blockstore(nodeName + "-bs", params.tempFileSystemMount)
        bs.size = "0GB" if params.tempFileSystemMax else "{}GB".format(params.tempFileSystemSize)
        bs.placement = "any"

    cmd = (
        "sudo /local/repository/post-boot.sh {} {} {} "
        ">> /local/logs/output_log.txt 2>&1"
    ).format(params.workflow, params.toolVersion, params.remoteDesktop)
    host.addService(pg.Execute(shell="bash", command=cmd))

    fpga = request.RawPC("fpga-" + nodeName)
    fpga.component_manager_id = umass
    fpga.component_id = "fpga-" + nodeName
    fpga.setUseTypeDefaultImage()
    fpga.SubNodeOf(host)

    storage_iface = host.addInterface("storage")
    storage_iface.component_id = "eth2"  # 40G

    router_iface = host.addInterface("router")
    router_iface.component_id = "eth3"  # 100G

    storage_link = lanB if local_link is lanA else lanA
    storage_link.addInterface(storage_iface)
    local_link.addInterface(router_iface)
    lanTransit.addInterface(router_iface)

    for link in testLinks:
        link.addInterface(router_iface)

    if params.connectFpgaPorts:
        fpga_local = fpga.addInterface("local")
        fpga_local.component_id = "eth0"
        local_link.addInterface(fpga_local)

        fpga_transit = fpga.addInterface("transit")
        fpga_transit.component_id = "eth1"
        lanTransit.addInterface(fpga_transit)

pc.printRequestRSpec(request)
